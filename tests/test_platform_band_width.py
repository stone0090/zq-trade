"""A DL search radius must never become PT price uncertainty."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

import numpy as np
import pandas as pd

from core.analyzer.platform import analyze_platform, _find_best_candidate
from core.report.chart import _draw_one_platform
from core.types import AnalyzerConfig, GradeScore, StructureResult


def fixture():
    values = np.tile(np.r_[np.linspace(98, 99.95, 12),
                           np.linspace(99.95, 98, 12)], 4)
    return pd.DataFrame(dict(Open=values-.02, High=values+.05,
                             Low=values-.05, Close=values, Volume=100.))


class PlatformBandWidthTests(unittest.TestCase):
    def test_recovery_search_radius_does_not_change_final_measurement(self):
        frame = fixture()
        dl = StructureResult(kline_count=len(frame), structure_start_idx=0,
                             structure_end_idx=len(frame)-1)
        for side, price in [('resistance', 100.), ('support', 97.95)]:
            results = [analyze_platform(frame, dl, market='us',
                       candidate_levels={side:[price, 4, radius]})
                       for radius in (.01, 10., 1000.)]
            self.assertEqual(results[0], results[1])
            self.assertEqual(results[0], results[2])
            self.assertGreater(getattr(results[0], side+'_touch_count'), 0)
            self.assertLess(getattr(results[0], side+'_zone_high')-
                            getattr(results[0], side+'_zone_low'), .2)

    def test_padding_uses_typical_body_not_an_unrelated_large_candle(self):
        for large_body in (0., 10., 100.):
            frame = fixture()
            frame.loc[0, ['Open', 'High', 'Low', 'Close']] = [98-large_body, 98.1, 97.9-large_body, 98.]
            config = AnalyzerConfig()
            level = _find_best_candidate(frame, [(100., 4)], 'resistance',
                                         .15, 20, 1., config)
            touches = [t[1] for t in level['touches']]
            span = max([100., *touches])-min([100., *touches])
            self.assertAlmostEqual(level['zone_high']-level['zone_low']-span, .02)

    def test_flat_bodies_do_not_manufacture_a_price_band(self):
        frame = pd.DataFrame(dict(Open=[99.]*30, Close=[99.]*30,
                                  High=[100.]*30, Low=[98.]*30, Volume=1.))
        level = _find_best_candidate(frame, [(100.,30)], 'resistance', .15,
                                     20, 1., AnalyzerConfig())
        self.assertEqual(level['zone_high'], level['zone_low'])

    def test_chart_uses_the_actual_measured_band_without_cosmetic_clamping(self):
        ax = Mock()
        _draw_one_platform(ax, 10, 90, 100., 100.08, 99.96,
                            [(20,100.,'resistance')], GradeScore.A, 'purple', 'PT')
        rectangle = ax.add_patch.call_args.args[0]
        self.assertAlmostEqual(rectangle.get_height(), .12)
        self.assertEqual(rectangle.get_x(), 10)
        self.assertEqual(rectangle.get_width(), 80)

    def test_PT_padding_is_remeasured_after_the_DL_origin_moves(self):
        from core.analyzer.scorer import run_full_analysis
        cases = json.loads((Path(__file__).parent/'fixtures/price_cycle_phase_cases.json').read_text())['cases']
        case = next(x for x in cases if x['symbol']=='300559')
        frame = pd.DataFrame(case['bars']).set_index('time')
        frame.index = pd.to_datetime(frame.index)
        card = run_full_analysis(frame, market=case['market'], direction='auto')
        dl, pt = card.dl_result, card.pt_result
        self.assertIn('pt-measurement', dl.boundary_selection_policy)
        segment = frame.iloc[dl.structure_start_idx:dl.structure_end_idx+1]
        padding = float((segment.Close-segment.Open).abs().median())*.5
        values = [pt.resistance_price]+[p[1] for p in pt.resistance_touches]
        self.assertAlmostEqual(pt.resistance_zone_low, min(values)-padding, delta=.0011)
        self.assertAlmostEqual(pt.resistance_zone_high, max(values)+padding, delta=.0011)


if __name__ == '__main__':
    unittest.main()
