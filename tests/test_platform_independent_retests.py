"""Recovery counts are independent leave/return events, not contact-bar totals."""
import unittest

import pandas as pd

from core.analyzer.platform import (
    _count_post_penetration_tests, _grade_platform,
    _post_penetration_test_indices,
)
from core.types import AnalyzerConfig, GradeScore


class IndependentPlatformRetestsTests(unittest.TestCase):
    def frame(self, rows):
        return pd.DataFrame(rows, columns=['Open', 'High', 'Low', 'Close'])

    def grade(self, count):
        return _grade_platform(dict(touch_count=3, shadow_pens=0, body_pens=1,
                                   post_pen_tests=count, avg_interval=20),
                               AnalyzerConfig())[0]

    def test_staying_in_band_after_penetration_is_not_a_retest(self):
        frame = self.frame([
            [99, 99.5, 98.8, 99.1],
            [101, 101.5, 100.8, 101.2],
            [99.9, 100, 99.5, 99.9],
            [99.9, 100.1, 99.5, 99.9],
        ])
        self.assertEqual(_post_penetration_test_indices(frame, 100, .2, 'resistance'), [])
        self.assertEqual(self.grade(0), GradeScore.C)

    def test_cross_band_open_gap_proves_order_and_does_not_recount_contacts(self):
        rows = [[99,99.5,98.8,99.1], [101,101.5,100.8,101.2],
                [99.7,100,99.5,99.9], [99.7,100.1,99.5,99.9],
                [99.7,100.1,99.5,99.9], [99,99.5,98.8,99.1],
                [99.7,100,99.5,99.9]]
        reflected = [[200-o,200-lo,200-hi,200-c] for o,hi,lo,c in rows]
        self.assertEqual(_post_penetration_test_indices(self.frame(rows[:5]), 100, .2, 'resistance'), [2])
        self.assertEqual(_post_penetration_test_indices(self.frame(rows), 100, .2, 'resistance'), [2, 6])
        self.assertEqual(_post_penetration_test_indices(self.frame(reflected), 100, .2, 'support'), [2, 6])

    def test_continuous_contacts_count_once_then_departure_allows_new_test(self):
        frame = self.frame([
            [99, 99.5, 98.8, 99.1],
            [101, 101.5, 100.8, 101.2],
            [99, 99.5, 98.8, 99.1],
            [99.7, 100, 99.5, 99.9],
            [99.8, 100.1, 99.5, 99.9],
            [99.7, 100.1, 99.5, 99.8],
            [99, 99.5, 98.8, 99.1],
            [99.7, 100, 99.5, 99.9],
        ])
        self.assertEqual(_post_penetration_test_indices(frame.iloc[:6], 100, .2, 'resistance'), [3])
        self.assertEqual(_post_penetration_test_indices(frame, 100, .2, 'resistance'), [3, 7])
        self.assertEqual(self.grade(1), GradeScore.C)
        self.assertEqual(self.grade(2), GradeScore.A)

    def test_later_body_penetration_resets_earlier_recovery_events(self):
        frame = self.frame([
            [99, 99.5, 98.8, 99.1],
            [101, 101.5, 100.8, 101.2],
            [99, 99.5, 98.8, 99.1],
            [99.7, 100, 99.5, 99.9],
            [99, 99.5, 98.8, 99.1],
            [99.7, 100, 99.5, 99.9],
            [101, 101.5, 100.8, 101.2],
            [101.1, 101.5, 100.9, 101.3],
            [99, 99.5, 98.8, 99.1],
            [99.7, 100, 99.5, 99.9],
        ])
        self.assertEqual(_post_penetration_test_indices(frame.iloc[:6], 100, .2, 'resistance'), [3, 5])
        self.assertEqual(_post_penetration_test_indices(frame, 100, .2, 'resistance'), [9])

    def test_support_is_symmetric_and_initial_outside_price_is_not_penetration(self):
        rows = [[99, 99.5, 98.8, 99.1], [101, 101.5, 100.8, 101.2],
                [99, 99.5, 98.8, 99.1], [99.7, 100, 99.5, 99.9],
                [99.8, 100.1, 99.5, 99.9], [99, 99.5, 98.8, 99.1],
                [99.7, 100, 99.5, 99.9]]
        reflected = [[200-o, 200-lo, 200-hi, 200-c] for o, hi, lo, c in rows]
        self.assertEqual(_post_penetration_test_indices(self.frame(rows), 100, .2, 'resistance'), [3, 6])
        self.assertEqual(_post_penetration_test_indices(self.frame(reflected), 100, .2, 'support'), [3, 6])
        initial_above = self.frame([[101, 101.5, 100.8, 101.2],
                                    [99, 99.5, 98.8, 99.1],
                                    [99.7, 100, 99.5, 99.9]])
        self.assertEqual(_count_post_penetration_tests(initial_above, 100, .2, 'resistance'), 0)

    def test_real_600378_cluster_is_one_return(self):
        # Actual OHLC, local structure bars 95..114 of the 300-bar cache slice
        # ending 2026-03-16 15:00. Slice CSV SHA-256:
        # 7d85c14a450eb896ee9e87722b8f4e0b837862ab40ccd56602e64dc20df0942a
        frame = self.frame([
            [37.73,38.42,37.51,38.03], [38.02,38.33,37.93,38.15],
            [38.16,38.91,38.15,38.59], [38.59,38.87,38.52,38.72],
            [38.6,39.18,37.22,37.29], [37.3,37.7,37.23,37.23],
            [37.25,37.5,36.69,36.78], [36.79,37,36.48,36.78],
            [36.34,37.62,36.33,37.23], [37.21,37.38,37.01,37.18],
            [37.15,38.1,37.08,37.86], [37.89,38.1,37.6,37.67],
            [38.33,38.33,37.22,37.43], [37.42,37.66,37.31,37.45],
            [37.48,37.7,37.21,37.41], [37.4,37.4,36.97,37.09],
            [37,37.58,36.52,37.26], [37.26,37.86,37.1,37.74],
            [37.74,37.77,37.44,37.58], [37.59,37.59,37.2,37.5],
        ])
        indices = _post_penetration_test_indices(frame, 38.173817383950684,
                                                .20290430370410847, 'resistance')
        self.assertEqual([95+i for i in indices], [105])
        self.assertEqual(self.grade(len(indices)), GradeScore.C)

    def test_real_avgo_must_first_leave_valid_side_before_returning(self):
        # Actual OHLC, local structure bars 142..160 of the cache slice
        # ending 2026-03-20 15:30. Slice CSV SHA-256:
        # dcd7161fb93d9fbcb4b860a9148ab9f50cdb78452938d493aa651f3e73b72eb5
        frame = self.frame([
            [341.82000732421875,345.8299865722656,340.5400085449219,344.9750061035156],
            [345.1000061035156,346.659912109375,341.6000061035156,341.77801513671875],
            [341.7648010253906,345.30999755859375,340.8900146484375,343.875],
            [343.8800048828125,347.25,341.3500061035156,346.8699951171875],
            [346.8500061035156,348.489990234375,344.4200134277344,345.82000732421875],
            [348.510009765625,353.1400146484375,347.5899963378906,348.8349914550781],
            [348.80999755859375,351.2598876953125,346.70001220703125,347.010009765625],
            [347,347.7974853515625,345.19000244140625,346.7300109863281],
            [346.760009765625,348.3999938964844,346.04998779296875,347.6700134277344],
            [347.67999267578125,347.81500244140625,342.1199951171875,343.8399963378906],
            [343.760009765625,344.2900085449219,340.79998779296875,342.5],
            [342.5,342.96990966796875,340.8306884765625,342.6000061035156],
            [342.5799865722656,345.79998779296875,340.7799987792969,343.2601013183594],
            [343.260009765625,343.8599853515625,340.7799987792969,341.3900146484375],
            [341.3900146484375,342.0299072265625,339.2200012207031,340.1199951171875],
            [340.19000244140625,342.9100036621094,340.1199951171875,340.79998779296875],
            [340.80999755859375,341.1000061035156,338.2200012207031,338.8550109863281],
            [338.79998779296875,340.94000244140625,338.7799987792969,340.3599853515625],
            [340.3599853515625,342,339.8599853515625,341.4800109863281],
        ])
        indices = _post_penetration_test_indices(frame, 342.8690263306519,
                                                1.384964027493343, 'resistance')
        self.assertEqual([142+i for i in indices], [160])
        self.assertEqual(self.grade(len(indices)), GradeScore.C)


if __name__ == '__main__':
    unittest.main()
