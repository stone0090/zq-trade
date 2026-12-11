"""PT event identity and quality are independent of fixed bar spacing."""
import unittest
import pandas as pd

from core.analyzer.platform import _count_touches, _grade_platform
from core.types import AnalyzerConfig, GradeScore


class PlatformEpisodeTests(unittest.TestCase):
    def frame(self, rows):
        return pd.DataFrame(rows, columns=['Open', 'High', 'Low', 'Close'])

    def test_continuous_contact_is_one_event_even_over_twenty_bars(self):
        frame = self.frame([[99, 100, 98.8, 99.9]] * 80)
        self.assertEqual(len(_count_touches(frame, 100, .2, 20, 'resistance')), 1)

    def test_separate_short_returns_are_not_removed_by_ideal_spacing(self):
        rows = [[98.2,98.4,98,98.2], [99.4,100,99.3,99.9],
                [98.2,98.4,98,98.2], [99.4,100,99.3,99.9],
                [98.2,98.4,98,98.2], [99.4,100,99.3,99.9]]
        frame = self.frame(rows)
        expected = [1, 3, 5]
        for ideal in (1, 20, 100):
            self.assertEqual([p[0] for p in _count_touches(frame,100,.2,ideal,'resistance')], expected)
        reflected = self.frame([[200-o,200-lo,200-hi,200-c] for o,hi,lo,c in rows])
        self.assertEqual([p[0] for p in _count_touches(reflected,100,.2,20,'support')], expected)

    def test_falling_through_resistance_is_not_a_test_from_below(self):
        frame = self.frame([[101,101.5,100.8,101.2],
                            [100,100.1,99.5,99.7],
                            [98.2,98.4,98,98.2],
                            [99.3,100,99.2,99.9]])
        self.assertEqual([p[0] for p in _count_touches(frame,100,.2,20,'resistance')], [3])

    def test_breakout_cancels_an_armed_test_until_a_new_departure(self):
        frame = self.frame([[99,99.4,98.8,99.1], [99,101.5,98.8,101],
                            [100,100.1,99.5,99.9]])
        self.assertEqual(_count_touches(frame,100,.2,20,'resistance'), [])

    def grade(self, **kw):
        values = dict(touch_count=3, body_pens=0, shadow_pens=0,
                      post_pen_tests=0, avg_interval=30, min_interval=30)
        values.update(kw)
        return _grade_platform(values, AnalyzerConfig())[0]

    def test_B_is_reachable_without_waiving_missing_tests(self):
        self.assertEqual(self.grade(min_interval=8), GradeScore.B)
        self.assertEqual(self.grade(touch_count=2, min_interval=8), GradeScore.C)
        self.assertEqual(self.grade(body_pens=1,post_pen_tests=1,min_interval=8), GradeScore.C)
        self.assertEqual(self.grade(body_pens=1,post_pen_tests=2), GradeScore.A)
        self.assertEqual(self.grade(body_pens=2,post_pen_tests=2), GradeScore.B)
        self.assertEqual(self.grade(), GradeScore.S)

    def test_one_close_pair_is_not_hidden_by_a_large_average(self):
        self.assertEqual(self.grade(avg_interval=80,min_interval=5,median_interval=40), GradeScore.A)

    def test_small_band_flickers_do_not_supply_independent_adjustments(self):
        rows = [[99,100,98.8,99.9], [99.6,99.7,99.3,99.6],
                [99.6,100,99.3,99.9]] * 4
        self.assertEqual(len(_count_touches(self.frame(rows),100,.2,20,'resistance')),1)

    def test_extra_close_returns_preserve_three_distributed_tests(self):
        # Historical 002465: the old sufficient set [38,64,84] remains present.
        # Adding [47,52] changes the median, but removes no prior evidence.
        for points in ([38,64,84],[38,47,52,64,84]):
            intervals=[b-a for a,b in zip(points,points[1:])]
            import statistics
            self.assertEqual(self.grade(touch_count=len(points),touches=[(i,100) for i in points],
                avg_interval=sum(intervals)/len(intervals),min_interval=min(intervals),
                median_interval=statistics.median(intervals),body_pens=1,post_pen_tests=2),GradeScore.A)
        self.assertEqual(self.grade(touch_count=5,touches=[(i,100) for i in [38,47,52,64,84]],
            min_interval=5,median_interval=10.5),GradeScore.A)
    def test_distributed_subset_does_not_waive_penetrations_or_recovery(self):
        values=dict(touch_count=5,touches=[(i,100) for i in [38,47,52,64,84]],min_interval=5,median_interval=10.5)
        self.assertEqual(self.grade(**values,body_pens=2,post_pen_tests=3),GradeScore.B)
        self.assertEqual(self.grade(**values,body_pens=1,post_pen_tests=1),GradeScore.C)
        self.assertEqual(self.grade(touch_count=4,touches=[(i,100) for i in [1,5,9,13]],min_interval=4,median_interval=4),GradeScore.B)


if __name__ == '__main__':
    unittest.main()
