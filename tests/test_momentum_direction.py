"""A long-only analysis must not adopt a bearish signal; fixtures are synthetic."""
import unittest
from unittest.mock import patch

import pandas as pd

from core.analyzer.momentum import analyze_momentum
from core.analyzer.scorer import run_full_analysis
from core.types import (StructureResult, PlatformResult, ContourResult,
                        ReleaseResult, SqueezeResult, GradeScore, ReleaseLevel)


def sample(direction='bearish'):
    bars = [{'Open':10., 'High':10.1, 'Low':9.9, 'Close':10., 'Volume':100.}
            for _ in range(14)]
    if direction == 'bearish':
        bars[-1] = {'Open':10., 'High':10.05, 'Low':9., 'Close':9.1, 'Volume':1000.}
    else:
        bars[-1] = {'Open':10., 'High':11., 'Low':9.95, 'Close':10.9, 'Volume':1000.}
    frame = pd.DataFrame(bars, index=pd.date_range('2026-01-05 10:30', periods=14, freq='h'))
    dl = StructureResult(score=GradeScore.S, passed=True, kline_count=11,
                         structure_start_idx=0, structure_end_idx=10,
                         range_high=10.2, range_low=9.8)
    pt = PlatformResult(score=GradeScore.A, passed=True, resistance_score=GradeScore.A,
                        resistance_price=10.2, support_price=9.8)
    ty = SqueezeResult(score=GradeScore.A, passed=True, pending=False,
                       squeeze_length=4, squeeze_start_idx=7, squeeze_end_idx=10,
                       avg_range=.2)
    return frame, dl, pt, ty


class MomentumDirectionTests(unittest.TestCase):
    def test_downward_break_does_not_confirm_long_momentum(self):
        frame, dl, pt, ty = sample()
        both = analyze_momentum(frame, dl, pt, ty)
        self.assertEqual(both.direction, 'bearish')
        self.assertFalse(both.pending)
        long = analyze_momentum(frame, dl, pt, ty, direction='bullish')
        self.assertTrue(long.pending)
        self.assertFalse(long.passed)
        self.assertEqual(long.trigger_idx, -1)

    def test_explicit_short_and_default_dual_side_remain_available(self):
        frame, dl, pt, ty = sample()
        short = analyze_momentum(frame, dl, pt, ty, direction='bearish')
        self.assertEqual(short.direction, 'bearish')
        self.assertTrue(short.broke_platform)
        self.assertFalse(short.pending)
        frame, dl, pt, ty = sample('bullish')
        long = analyze_momentum(frame, dl, pt, ty, direction='bullish')
        self.assertEqual(long.direction, 'bullish')
        self.assertTrue(long.broke_platform)
        self.assertTrue(analyze_momentum(frame, dl, pt, ty, direction='bearish').pending)

    def test_cn_pipeline_keeps_release_and_momentum_in_the_same_long_direction(self):
        frame, dl, pt, ty = sample()
        with patch('core.analyzer.scorer.analyze_structure', return_value=dl), \
             patch('core.analyzer.scorer.analyze_platform', return_value=pt), \
             patch('core.analyzer.scorer.analyze_contour', return_value=ContourResult(score=GradeScore.A, passed=True)), \
             patch('core.analyzer.scorer.analyze_release', return_value=ReleaseResult(score=ReleaseLevel.FIRST, passed=True)), \
             patch('core.analyzer.scorer.analyze_squeeze', return_value=ty):
            cn = run_full_analysis(frame, market='cn')
        self.assertTrue(cn.dn_result.pending)
        self.assertNotEqual(cn.dn_result.direction, 'bearish')
        self.assertNotIn(cn.position_size, ('1R', '0.5R'))

    def test_invalid_direction_is_not_silently_used(self):
        frame, dl, pt, ty = sample()
        with self.assertRaises(ValueError):
            analyze_momentum(frame, dl, pt, ty, direction='sideways')

    def test_us_explicit_long_uses_resistance_grade_even_when_support_is_stronger(self):
        frame, dl, pt, ty = sample()
        pt.resistance_score=GradeScore.C
        pt.support_score=GradeScore.S
        pt.platform_type='support'
        pt.score=GradeScore.S
        with patch('core.analyzer.scorer.analyze_structure', return_value=dl), \
             patch('core.analyzer.scorer.analyze_platform', return_value=pt):
            card=run_full_analysis(frame,market='us',direction='long')
        self.assertEqual(card.pt_result.platform_type,'resistance')
        self.assertEqual(card.pt_result.score,GradeScore.C)
        self.assertIsNotNone(card.lk_result)
        self.assertEqual(card.position_size,'不做')


if __name__ == '__main__':
    unittest.main()
