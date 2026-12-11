"""Separate a visible weak entry from no trigger, using synthetic OHLC only."""
import unittest

import pandas as pd

from core.analyzer.momentum import analyze_momentum
from core.decision import standard_analysis_position
from core.serializer import scorecard_to_dict, extract_grades
from core.types import (AnalyzerConfig, StructureResult, PlatformResult,
                        SqueezeResult, ScoreCard, GradeScore)


def fixture(last, *, max_merged=1, direction='bullish'):
    bars = [dict(Open=10., High=10.1, Low=9.9, Close=10., Volume=100.)
            for _ in range(14)]
    bars[-1] = dict(last, Volume=500.)
    frame = pd.DataFrame(bars)
    dl = StructureResult(score=GradeScore.S, passed=True, kline_count=13,
                         structure_start_idx=0, structure_end_idx=12,
                         range_high=10.2, range_low=9.8)
    pt = PlatformResult(resistance_price=10.2, support_price=9.8)
    ty = SqueezeResult(score=GradeScore.A, passed=True, pending=False,
                       squeeze_length=4, squeeze_start_idx=9, squeeze_end_idx=12,
                       avg_range=.2)
    config = AnalyzerConfig(dn_max_merged=max_merged)
    return frame, dl, pt, ty, config, direction


def analyze(parts):
    frame, dl, pt, ty, config, direction = parts
    return analyze_momentum(frame, dl, pt, ty, config, direction=direction)


class MomentumObservedAttemptTests(unittest.TestCase):
    def test_gap_displacement_cannot_replace_weak_long_body(self):
        parts = fixture(dict(Open=11., High=11.1, Low=10.99, Close=11.08))
        dn = analyze(parts)
        self.assertEqual(dn.trigger_idx, 13)
        self.assertTrue(dn.broke_platform)
        self.assertAlmostEqual(dn.trigger_range, .08)
        self.assertEqual(dn.force_ratio, .4)
        self.assertFalse(dn.pending)
        self.assertFalse(dn.passed)
        self.assertEqual(dn.score, GradeScore.C)
        self.assertEqual(dn.assessment_status, 'observed_insufficient_force')
        card = ScoreCard(dn_result=dn)
        self.assertEqual(extract_grades(scorecard_to_dict(card))['dn_grade'], 'C')
        self.assertEqual(standard_analysis_position(card)[0], '不做')

    def test_weak_short_body_is_measured_in_its_own_direction(self):
        dn = analyze(fixture(dict(Open=9., High=9.01, Low=8.9, Close=8.92),
                             direction='bearish'))
        self.assertEqual(dn.direction, 'bearish')
        self.assertFalse(dn.pending)
        self.assertEqual(dn.score, GradeScore.C)

    def test_no_visible_break_remains_pending(self):
        dn = analyze(fixture(dict(Open=10., High=10.1, Low=9.9, Close=10.)))
        self.assertTrue(dn.pending)
        self.assertEqual(dn.trigger_idx, -1)
        self.assertEqual(dn.assessment_status, 'not_observed')
        self.assertEqual(extract_grades(scorecard_to_dict(ScoreCard(dn_result=dn)))['dn_grade'], '待定')

    def test_adverse_single_body_outside_level_is_not_favorable_momentum(self):
        for direction, last in (
            ('bullish', dict(Open=11., High=11.1, Low=10.8, Close=10.9)),
            ('bearish', dict(Open=9., High=9.2, Low=8.9, Close=9.1)),
        ):
            with self.subTest(direction=direction):
                dn = analyze(fixture(last, direction=direction))
                self.assertTrue(dn.pending)
                self.assertEqual(dn.trigger_idx, -1)

    def test_strong_observed_single_keeps_existing_score(self):
        dn = analyze(fixture(dict(Open=10., High=11., Low=9.98, Close=10.9)))
        self.assertEqual(dn.score, GradeScore.S)
        self.assertTrue(dn.passed)
        self.assertFalse(dn.pending)
        self.assertEqual(dn.assessment_status, 'observed_graded')

    def test_minimum_existing_force_threshold_is_not_redefined(self):
        for body, expected in ((.28, GradeScore.C), (.30, GradeScore.B)):
            with self.subTest(body=body):
                dn = analyze(fixture(dict(Open=11., High=11.4, Low=10.99, Close=11.+body)))
                self.assertEqual(dn.score, expected)
                self.assertFalse(dn.pending)

    def test_three_bar_mapping_gap_remains_unresolved(self):
        parts = fixture(dict(Open=10.39, High=10.41, Low=10.38, Close=10.4), max_merged=3)
        frame, dl, pt, ty, config, direction = parts
        dl.structure_end_idx = 10
        dl.kline_count = 11
        ty.squeeze_end_idx = 10
        dl.range_high = 10.35
        # Tiny single outside the level; only three bars have sufficient force.
        frame.loc[:10, 'High'] = 10.5
        frame.loc[:10, 'Low'] = 9.5
        frame.loc[11, ['Open','High','Low','Close']] = [9.6,10.01,9.59,10.]
        frame.loc[12, ['Open','High','Low','Close']] = [10.,10.21,9.99,10.2]
        ty.avg_range = .4
        dn = analyze(parts)
        self.assertEqual(dn.merged_count, 3)
        self.assertGreaterEqual(dn.force_ratio, config.dn_force_ratio_b)
        self.assertTrue(dn.pending)
        self.assertEqual(dn.assessment_status, 'merged_grade_unresolved')

    def test_missing_or_zero_force_basis_is_not_confirmed_failure(self):
        for avg in (float('inf'), 0.):
            with self.subTest(avg=avg):
                parts = fixture(dict(Open=11., High=11.1, Low=10.99, Close=11.08))
                frame, dl, pt, ty, config, direction = parts
                ty.avg_range = avg
                if avg == 0.:
                    frame.loc[:12, 'High'] = frame.loc[:12, 'Low'] = 10.
                dn = analyze(parts)
                self.assertTrue(dn.pending)
                self.assertEqual(dn.assessment_status, 'force_basis_unavailable')

    def test_missing_structure_is_unknown_not_a_computed_C(self):
        parts = fixture(dict(Open=11., High=11.1, Low=10.99, Close=11.08))
        parts[1].kline_count = 0
        self.assertTrue(analyze(parts).pending)

    def test_later_strong_move_does_not_rewrite_earlier_weak_input(self):
        parts = fixture(dict(Open=11., High=11.1, Low=10.99, Close=11.08))
        earlier = analyze(parts)
        parts[0].loc[14] = dict(Open=11.08, High=12., Low=11.07, Close=11.98, Volume=1000.)
        later = analyze(parts)
        self.assertEqual(earlier.score, GradeScore.C)
        self.assertEqual(earlier.trigger_idx, 13)
        self.assertEqual(later.score, GradeScore.S)
        self.assertEqual(later.trigger_idx, 14)


if __name__ == '__main__':
    unittest.main()
