"""PT boundary refinement must preserve the actual bars used as evidence."""
import copy
import unittest
import numpy as np
import pandas as pd

from core.analyzer.platform import activate_platform
from core.analyzer.scorer import _refine_dl_from_pt, _check_last_test_adjustment
from core.types import (
    AnalyzerConfig, GradeScore, MomentumResult, PlatformResult, ScoreCard,
    SqueezeResult, StructureResult,
)


class RefinedPlatformCoordinatesTests(unittest.TestCase):
    def frame(self):
        close = 100 + np.sin(np.arange(300) / 8)
        return pd.DataFrame(dict(Open=close, High=close+.2, Low=close-.2,
                                 Close=close, Volume=100.),
                            index=pd.date_range('2026-01-01', periods=300, freq='h'))

    def case(self, active='resistance'):
        dl = StructureResult(
            score=GradeScore.S, passed=True, kline_count=200,
            structure_start_idx=10, structure_end_idx=209,
        )
        pt = PlatformResult(
            resistance_price=100, support_price=90,
            resistance_touches=[(80, 100.1, 'resistance'),
                                (150, 100.0, 'resistance'),
                                (190, 100.2, 'resistance')],
            support_touches=[(90, 89.9, 'support'), (170, 90.0, 'support')],
        )
        activate_platform(pt, 'bullish' if active == 'resistance' else 'bearish')
        return dl, pt

    def absolute(self, start, points):
        return [(start + p[0], *p[1:]) for p in points]

    def test_refinement_keeps_both_sides_on_the_original_bars(self):
        dl, pt = self.case()
        expected_resistance = self.absolute(dl.structure_start_idx, pt.resistance_touches)
        expected_support = self.absolute(dl.structure_start_idx, pt.support_touches)
        old_alias = pt.touch_points
        old_points = copy.deepcopy(old_alias)

        _refine_dl_from_pt(dl, pt, df=self.frame())

        self.assertEqual(dl.structure_start_idx, 70)
        self.assertEqual(dl.kline_count, 140)
        self.assertEqual(self.absolute(dl.structure_start_idx, pt.resistance_touches), expected_resistance)
        self.assertEqual(self.absolute(dl.structure_start_idx, pt.support_touches), expected_support)
        self.assertIs(pt.touch_points, pt.resistance_touches)
        self.assertEqual(old_alias, old_points)  # No double mutation through alias.
        for point in pt.resistance_touches + pt.support_touches:
            self.assertGreaterEqual(point[0], 0)
            self.assertLess(point[0], dl.kline_count)

    def test_switching_active_side_cannot_restore_stale_coordinates(self):
        dl, pt = self.case(active='support')
        expected = {
            'support': self.absolute(dl.structure_start_idx, pt.support_touches),
            'resistance': self.absolute(dl.structure_start_idx, pt.resistance_touches),
        }
        _refine_dl_from_pt(dl, pt, df=self.frame())
        self.assertIs(pt.touch_points, pt.support_touches)
        for direction, side in (('bullish', 'resistance'), ('bearish', 'support')):
            activate_platform(pt, direction)
            self.assertEqual(self.absolute(dl.structure_start_idx, pt.touch_points), expected[side])

    def test_adjustment_warning_uses_actual_last_test_after_refinement(self):
        dl, pt = self.case()
        _refine_dl_from_pt(dl, pt, df=self.frame())
        card = ScoreCard(
            dl_result=dl, pt_result=pt,
            ty_result=SqueezeResult(pending=False, squeeze_length=4, squeeze_start_idx=205,
                                    squeeze_end_idx=208),
            dn_result=MomentumResult(pending=True),
        )
        _check_last_test_adjustment(card, AnalyzerConfig())
        warning = pt.reasoning[-1]
        self.assertIn('最后一次测试(idx=200)', warning)
        self.assertIn('仅间隔5根K线', warning)

    def test_unchanged_boundary_keeps_coordinates_and_alias(self):
        dl, pt = self.case()
        pt.resistance_touches.insert(0, (5, 100.0, 'resistance'))
        before = copy.deepcopy(pt.touch_points)
        active = pt.touch_points
        _refine_dl_from_pt(dl, pt, df=self.frame())
        self.assertEqual(dl.structure_start_idx, 10)
        self.assertEqual(pt.touch_points, before)
        self.assertIs(pt.touch_points, active)
        self.assertIs(pt.touch_points, pt.resistance_touches)

    def test_real_reproduction_coordinate_contract_does_not_plot_past_cutoff(self):
        # Positions captured from the real 600211 300-bar slice ending
        # 2026-03-16 15:00. This verifies coordinates, not teacher GT quality.
        dl = StructureResult(kline_count=300, structure_start_idx=0,
                             structure_end_idx=299)
        pt = PlatformResult(platform_type='resistance',
                            resistance_touches=[(121, 11.0, 'resistance'),
                                                (154, 11.0, 'resistance'),
                                                (176, 11.0, 'resistance'),
                                                (299, 11.0, 'resistance')])
        pt.touch_points = pt.resistance_touches
        _refine_dl_from_pt(dl, pt, df=self.frame())
        self.assertEqual(dl.structure_start_idx, 101)
        self.assertEqual([dl.structure_start_idx + p[0] for p in pt.touch_points],
                         [121, 154, 176, 299])
        self.assertEqual(dl.structure_start_idx + pt.touch_points[-1][0],
                         dl.structure_end_idx)


if __name__ == '__main__':
    unittest.main()
