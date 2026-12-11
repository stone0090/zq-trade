"""Every component must measure the same PT-refined price window."""
import copy
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from core.analyzer import scorer
from core.analyzer.momentum import analyze_momentum
from core.analyzer.structure import measure_explicit_structure
from core.types import AnalyzerConfig, GradeScore, PlatformResult, SqueezeResult


def prices(prefix=130.):
    close = np.r_[np.linspace(prefix-15, prefix, 70),
                  100+np.sin(np.arange(141)/6)*.2]
    frame = pd.DataFrame(dict(Open=close-.02, High=close+.15, Low=close-.15,
                              Close=close, Volume=100.),
                         index=pd.date_range('2026-01-01', periods=211, freq='h'))
    frame.iloc[210] = [100., 102.2, 99.9, 102., 200.]
    return frame


def candidate(frame):
    dl = measure_explicit_structure(frame, 10, 209)
    dl.boundary_selection_policy = 'automatic-fixture-v1'
    dl.flaws = ['结构前有急跌（旧范围）', '结构向右上倾斜（旧范围）']
    dl.reasoning = ['原候选范围及价格记录']
    pt = PlatformResult(platform_type='resistance', resistance_score=GradeScore.A,
                        resistance_price=100.2, resistance_zone_low=100.1,
                        resistance_zone_high=100.3,
                        resistance_touches=[(80, 100.2, 'resistance'),
                                            (150, 100.2, 'resistance'),
                                            (190, 100.2, 'resistance')])
    pt.touch_points = pt.resistance_touches
    return dl, pt


class RefinedMeasurementTests(unittest.TestCase):
    def test_retained_window_defines_geometry_and_old_context_is_removed(self):
        frame = prices(); dl, pt = candidate(frame)
        scorer._refine_dl_from_pt(dl, pt, df=frame)
        self.assertEqual((dl.structure_start_idx, dl.structure_end_idx, dl.kline_count),
                         (70, 209, 140))
        segment = frame.iloc[70:210]
        self.assertAlmostEqual(dl.range_high, np.percentile(segment.High, 95))
        self.assertAlmostEqual(dl.range_low, np.percentile(segment.Low, 5))
        self.assertAlmostEqual(dl.range_pct, round(
            (np.percentile(segment.High, 95)-np.percentile(segment.Low, 5))
            /segment.Close.mean()*100, 2))
        slope = np.polyfit(np.arange(140), segment.Close.to_numpy(), 1)[0]
        self.assertEqual(dl.structure_slope, round(slope/segment.Close.mean()*100, 4))
        prior = frame.Close.iloc[40:70]
        expected_prior = np.polyfit(np.arange(30), prior.to_numpy(), 1)[0]/prior.mean()*100
        self.assertEqual(dl.prior_trend_slope, round(expected_prior, 4))
        self.assertFalse(any('旧范围' in x for x in dl.flaws))
        self.assertIn('PT修正前候选记录：', dl.reasoning[0])
        self.assertIn('边界语义未验证', dl.reasoning[-1])

    def test_excluded_old_prices_cannot_change_new_geometry_or_breakout(self):
        outputs = []
        for prefix in (130., 190.):
            frame = prices(prefix); dl, pt = candidate(frame)
            scorer._refine_dl_from_pt(dl, pt, df=frame)
            dn = analyze_momentum(frame, dl, pt, SqueezeResult(), direction='bullish')
            outputs.append((dl.range_high, dl.range_low, dl.range_pct,
                            dl.structure_slope, dn.pending, dn.trigger_idx))
        self.assertEqual(outputs[0], outputs[1])
        self.assertFalse(outputs[0][4])
        self.assertEqual(outputs[0][5], 210)

    def test_retained_prices_change_measurements_without_changing_indices(self):
        first = prices(); second = first.copy()
        second.iloc[70:210, second.columns.get_loc('High')] += .5
        outcomes = []
        for frame in (first, second):
            dl, pt = candidate(frame)
            scorer._refine_dl_from_pt(dl, pt, df=frame)
            outcomes.append(dl)
        self.assertEqual(outcomes[0].structure_start_idx, outcomes[1].structure_start_idx)
        self.assertAlmostEqual(outcomes[1].range_high-outcomes[0].range_high, .5)

    def test_invalid_input_is_rejected_before_either_result_is_mutated(self):
        for change in ('nan', 'high_below_close', 'duplicate_clock'):
            frame = prices(); dl, pt = candidate(frame)
            before = copy.deepcopy((dl, pt))
            if change == 'nan': frame.iloc[100, 0] = np.nan
            elif change == 'high_below_close': frame.iloc[100, 1] = .1
            else: frame.index = pd.DatetimeIndex([frame.index[0]]*len(frame))
            with self.subTest(change=change), self.assertRaises(ValueError):
                scorer._refine_dl_from_pt(dl, pt, df=frame)
            self.assertEqual((dl, pt), before)

    def test_no_boundary_change_preserves_all_fields_and_active_alias(self):
        frame = prices(); dl, pt = candidate(frame)
        pt.resistance_touches.insert(0, (5, 100.2, 'resistance'))
        before = copy.deepcopy((dl, pt)); active = pt.touch_points
        scorer._refine_dl_from_pt(dl, pt, df=frame)
        self.assertEqual((dl, pt), before)
        self.assertIs(pt.touch_points, active)

    def test_full_pipeline_passes_remeasured_window_to_downstream_components(self):
        frame = prices(); dl, pt = candidate(frame)
        with patch.object(scorer, 'analyze_structure', return_value=dl), \
             patch.object(scorer, 'analyze_platform', return_value=pt), \
             patch.object(scorer, 'analyze_momentum', wraps=scorer.analyze_momentum) as momentum:
            card = scorer.run_full_analysis(frame, direction='long', market='us')
        used = momentum.call_args.args[1]
        self.assertIs(used, card.dl_result)
        self.assertLess(used.range_high, 101.)
        self.assertEqual(card.dn_result.trigger_idx, 210)
        self.assertFalse(card.dn_result.pending)


if __name__ == '__main__':
    unittest.main()
