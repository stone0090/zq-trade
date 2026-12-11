"""TY candle measurements must not flip after a launch; state is separate."""
import copy
import unittest
from unittest.mock import patch

import pandas as pd

from core.analyzer.scorer import run_full_analysis
from core.analyzer.squeeze import analyze_squeeze, qualify_squeeze_after_launch
from core.decision import standard_analysis_position
from core.types import (AnalyzerConfig, StructureResult, PlatformResult,
                        MomentumResult, SqueezeResult, GradeScore, ContourResult,
                        ReleaseResult, ReleaseLevel, ScoreCard)


class SqueezeLaunchConsistencyTests(unittest.TestCase):
    def frame(self, count=2, *, launch=True, long_wicks=True):
        rows = [dict(Open=100., High=101., Low=99., Close=100.8, Volume=100.) for _ in range(32)]
        rows += [dict(Open=100., High=100.9 if long_wicks else 100.2,
                      Low=99.1 if long_wicks else 99.9, Close=100.1,
                      Volume=100.) for _ in range(count)]
        if launch:
            rows.append(dict(Open=106., High=111., Low=105.5, Close=110., Volume=500.))
        frame = pd.DataFrame(rows)
        frame.index = pd.date_range('2026-01-05 10:30', periods=len(rows), freq='h')
        return frame

    def squeeze(self, frame):
        structure = StructureResult(passed=True, kline_count=len(frame),
                                    structure_start_idx=0, structure_end_idx=len(frame)-1)
        platform = PlatformResult(resistance_zone_high=105.)
        # Fixed ATR isolates the metric switch; actual frozen data is replayed separately.
        with patch('core.analyzer.squeeze.calc_atr', side_effect=lambda df: pd.Series(1., index=df.index)):
            result = analyze_squeeze(frame, structure, platform=platform)
        return result

    def launch(self, frame, **kwargs):
        fields = dict(pending=False, direction='bullish', broke_platform=True,
                      trigger_idx=len(frame)-1, merged_count=1, passed=True, score=GradeScore.S)
        fields.update(kwargs)
        return MomentumResult(**fields)

    def test_long_wick_candles_keep_body_count_before_and_after_launch(self):
        for count in (1, 2, 4, 6):
            with self.subTest(count=count):
                before = self.squeeze(self.frame(count, launch=False))
                after = self.squeeze(self.frame(count))
                self.assertEqual(before.squeeze_length, count)
                self.assertEqual(after.squeeze_length, count)
                self.assertEqual(before.squeeze_start_idx, after.squeeze_start_idx)
                self.assertEqual(before.squeeze_end_idx, after.squeeze_end_idx)
                self.assertEqual(after.measurement_policy, 'ty-body-consistent-v1')

    def test_wicks_still_contribute_to_quality(self):
        short = self.squeeze(self.frame(4, long_wicks=False))
        long = self.squeeze(self.frame(4, long_wicks=True))
        self.assertEqual(short.squeeze_length, long.squeeze_length)
        self.assertGreater(long.avg_range_ratio, short.avg_range_ratio)
        self.assertLessEqual(long.score.value, short.score.value)

    def test_one_non_small_gap_uses_same_boundary_as_candidate_count(self):
        for gap_body in (.8, 1.2):
            for launch in (False, True):
                with self.subTest(gap_body=gap_body, launch=launch):
                    frame = self.frame(4, launch=False, long_wicks=False)
                    rows = [dict(Open=100.15, High=101.6, Low=99.9,
                                 Close=100.15+gap_body, Volume=100.)]
                    if launch:
                        rows.append(dict(Open=106., High=111., Low=105.5,
                                         Close=110., Volume=500.))
                    extra = pd.DataFrame(rows, index=pd.date_range(
                        frame.index[-1]+pd.Timedelta(hours=1), periods=len(rows), freq='h'))
                    combined = pd.concat([frame, extra])
                    result = self.squeeze(combined)
                    self.assertEqual(result.squeeze_length, 4)
                    self.assertEqual(result.squeeze_end_idx, len(frame)-1)
                    self.assertNotIn(len(frame), range(result.squeeze_start_idx,
                                                       result.squeeze_end_idx+1))
                    self.assertEqual(result.gap_to_trigger, 2 if launch else 1)

    def test_two_non_small_bodies_are_not_bridged_into_an_older_TY(self):
        frame = self.frame(4, launch=False, long_wicks=False)
        extra = pd.DataFrame([
            dict(Open=100.15, High=101.6, Low=99.9, Close=100.95, Volume=100.),
            dict(Open=100.95, High=102., Low=100.5, Close=101.75, Volume=100.),
            dict(Open=106., High=111., Low=105.5, Close=110., Volume=500.)],
            index=pd.date_range(frame.index[-1]+pd.Timedelta(hours=1), periods=3, freq='h'))
        combined = pd.concat([frame, extra])
        result = self.squeeze(combined)
        self.assertEqual(result.squeeze_length, 0)
        qualify_squeeze_after_launch(result, self.launch(combined))
        self.assertEqual(result.score, GradeScore.C)
        self.assertFalse(result.passed)

    def test_observed_zero_one_two_prelaunch_candidates_fail_only_after_actual_launch(self):
        for count in (0, 1, 2):
            with self.subTest(count=count):
                frame = self.frame(count)
                result = self.squeeze(frame)
                self.assertTrue(result.pending)
                self.assertEqual(result.squeeze_length, count)
                qualify_squeeze_after_launch(result, self.launch(frame))
                self.assertFalse(result.pending)
                self.assertEqual(result.score, GradeScore.C)
                self.assertEqual(result.formation_status, 'insufficient_before_launch')
                self.assertEqual(result.squeeze_length, count)
                if count:
                    self.assertEqual(result.gap_to_trigger, 1)
                card = ScoreCard(ty_result=result)
                self.assertEqual(standard_analysis_position(card)[0], '不做')

    def test_prelaunch_wait_is_preserved(self):
        for count in (0, 1, 2):
            frame = self.frame(count, launch=False)
            result = self.squeeze(frame)
            qualify_squeeze_after_launch(result, MomentumResult(pending=True))
            self.assertTrue(result.pending)
            self.assertEqual(result.formation_status, 'not_yet_formed')

    def test_pending_or_stale_or_wrong_direction_trigger_cannot_confirm_failure(self):
        frame = self.frame(2)
        for kwargs in (dict(pending=True), dict(broke_platform=False),
                       dict(direction='unknown'), dict(trigger_idx=len(frame)-2),
                       dict(merged_count=2)):
            with self.subTest(kwargs=kwargs):
                result = self.squeeze(frame)
                before = copy.deepcopy(result)
                qualify_squeeze_after_launch(result, self.launch(frame, **kwargs))
                self.assertEqual(result, before)

    def test_unknown_and_zero_range_data_do_not_become_C(self):
        frame = self.frame(2)
        for result in (SqueezeResult(), SqueezeResult(sequence_observation_status='data_gap',
                        sequence_evaluation_end_idx=len(frame)-2)):
            qualify_squeeze_after_launch(result, self.launch(frame))
            self.assertTrue(result.pending)
        frame.iloc[-3, frame.columns.get_loc('High')] = 100.
        frame.iloc[-3, frame.columns.get_loc('Low')] = 100.
        result = self.squeeze(frame)
        self.assertEqual(result.sequence_observation_status, 'data_gap')
        qualify_squeeze_after_launch(result, self.launch(frame))
        self.assertTrue(result.pending)

    def test_already_formed_sequence_is_not_changed(self):
        frame = self.frame(4, long_wicks=False)
        result = self.squeeze(frame)
        self.assertFalse(result.pending)
        before = copy.deepcopy(result)
        qualify_squeeze_after_launch(result, self.launch(frame))
        self.assertEqual(result, before)

    def test_orchestrator_finalizes_after_actual_momentum_analysis(self):
        frame = self.frame(2)
        structure = StructureResult(passed=True, score=GradeScore.S, kline_count=len(frame),
                                    structure_start_idx=0, structure_end_idx=len(frame)-1)
        platform = PlatformResult(passed=True, score=GradeScore.A,
                                  resistance_score=GradeScore.A, resistance_zone_high=105.,
                                  resistance_price=105.)
        with patch('core.analyzer.scorer.analyze_structure', return_value=structure), \
             patch('core.analyzer.scorer.analyze_platform', return_value=platform), \
             patch('core.analyzer.scorer.analyze_contour', return_value=ContourResult(passed=True, score=GradeScore.A)), \
             patch('core.analyzer.scorer.analyze_release', return_value=ReleaseResult(passed=True, score=ReleaseLevel.FIRST)), \
             patch('core.analyzer.scorer.analyze_momentum', return_value=self.launch(frame)), \
             patch('core.analyzer.squeeze.calc_atr', side_effect=lambda df: pd.Series(1., index=df.index)):
            result = run_full_analysis(frame, symbol='TEST', market='us', direction='long')
        self.assertEqual(result.ty_result.squeeze_length, 2)
        self.assertFalse(result.ty_result.pending)
        self.assertEqual(result.ty_result.score, GradeScore.C)
        self.assertEqual(result.position_size, '不做')


if __name__ == '__main__':
    unittest.main()
