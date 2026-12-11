"""A qualification threshold must not choose its own candidate boundaries."""
import copy
import unittest
import numpy as np
import pandas as pd

from core.analyzer.structure import analyze_structure
from core.analyzer.scorer import _refine_dl_from_pt
from core.types import AnalyzerConfig, GradeScore, StructureResult, PlatformResult


class StructureLengthIndependenceTests(unittest.TestCase):
    def prices(self):
        # Earlier wide prices, an intermediate shelf, then a tight final shelf.
        # The old >=minimum preference kept the intermediate shelf to get S.
        close = np.r_[100+np.sin(np.arange(100)/4)*10,
                      105+np.sin(np.arange(50))*.1,
                      100+np.sin(np.arange(50))*.1]
        opens = np.r_[close[0], close[:-1]]
        return pd.DataFrame(dict(Open=opens, High=np.maximum(opens, close)+.1,
                                 Low=np.minimum(opens, close)-.1,
                                 Close=close, Volume=100.))

    def test_minimum_changes_grade_but_not_geometrical_selection(self):
        frame = self.prices()
        outcomes = []
        for minimum in (30, 60, 90, 120):
            result = analyze_structure(frame, AnalyzerConfig(
                dl_min_klines=minimum, dl_max_range_pct=3,
                dl_max_drift_pct=3, dl_flat_slope_threshold=2.))
            outcomes.append(result)
            self.assertEqual(result.passed, result.kline_count >= minimum)
            self.assertEqual(result.score, GradeScore.S if result.passed else GradeScore.C)
        self.assertEqual(len({(r.structure_start_idx, r.structure_end_idx,
                               r.kline_count, r.range_high, r.range_low)
                              for r in outcomes}), 1)
        self.assertLess(outcomes[0].kline_count, 60)
        self.assertTrue(outcomes[0].passed)
        self.assertFalse(outcomes[2].passed)

    def test_pt_refinement_preserves_boundaries_and_respects_configured_minimum(self):
        original = StructureResult(kline_count=200, structure_start_idx=10,
                                    structure_end_idx=209)
        platform = PlatformResult(platform_type='resistance',
                                  resistance_touches=[(80, 100., 'resistance'),
                                                      (190, 100., 'resistance')])
        outcomes = []
        frame = pd.DataFrame(dict(Open=100., High=101., Low=99.,
                                  Close=100., Volume=100.),
                             index=pd.date_range('2026-01-01', periods=210, freq='h'))
        for minimum in (90, 150):
            result, pt = copy.deepcopy(original), copy.deepcopy(platform)
            _refine_dl_from_pt(result, pt, AnalyzerConfig(dl_min_klines=minimum), df=frame)
            outcomes.append(result)
            self.assertEqual(result.passed, result.kline_count >= minimum)
        self.assertEqual(outcomes[0].structure_start_idx, outcomes[1].structure_start_idx)
        self.assertEqual(outcomes[0].kline_count, outcomes[1].kline_count)
        self.assertTrue(outcomes[0].passed)
        self.assertFalse(outcomes[1].passed)


if __name__ == '__main__':
    unittest.main()
