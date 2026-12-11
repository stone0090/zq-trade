import unittest
from .parent_pt_reactions import completed_tests


class ParentPTReactionTest(unittest.TestCase):
    def test_wick_overshoot_retained_close_differs_from_upper_layer(self):
        rows=[dict(Open=o,High=h,Low=l,Close=c) for o,h,l,c in [
            (9.5,9.6,9.3,9.5),(9.8,10.8,9.7,10.),(9.6,9.7,9.2,9.3),
            (9.5,9.6,9.2,9.5),(10.,10.8,9.9,10.7),(9.5,9.6,9.1,9.3)]]
        r=completed_tests(rows,[9.9,10.1],.2)
        self.assertTrue(r[0]['accepted']);self.assertFalse(r[1]['accepted'])
        self.assertTrue(r[1]['approached']);self.assertFalse(r[1]['retained'])

    def test_unfinished_last_touch_is_not_completed(self):
        rows=[dict(Open=x,High=x+.1,Low=x-.1,Close=x) for x in (9.4,9.5,10.)]
        self.assertEqual(completed_tests(rows,[9.9,10.1],.2),[])

    def test_adjacent_touch_candles_are_one_reaction(self):
        rows=[dict(Open=x,High=x+.1,Low=x-.1,Close=x) for x in (9.4,10.,10.,9.3,9.2)]
        self.assertEqual(len(completed_tests(rows,[9.9,10.1],.2)),1)
