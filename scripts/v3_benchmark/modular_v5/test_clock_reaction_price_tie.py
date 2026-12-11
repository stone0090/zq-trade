import unittest
from .contracts import Context
from .test_clock_reaction_price import dataset
from . import clock_reaction_price_tie as m


class TestClockReactionPriceTie(unittest.TestCase):
    def test_numeric_midpoint_ties_use_recency(self):
        choices=[dict(center=7.19,pivots=[1,2,4]),dict(center=7.21,pivots=[1,2,5])]
        old=m.select_nearest(choices,7.2,.07)
        new=m.select_nearest([{**r,'center':3*r['center']+7} for r in choices],3*7.2+7,.21)
        self.assertEqual(old['pivots'],new['pivots']);self.assertEqual(old['pivots'],[1,2,5])

    def test_measured_value_and_mirror_same_price_object(self):
        ds=dataset();old=m.measure(Context.freeze(ds,56,'long'),[0,55])
        for b in ds['bars']:
            o,h,l,c=(b[k] for k in ('Open','High','Low','Close'));b.update(Open=40-o,High=40-l,Low=40-h,Close=40-c)
        new=m.measure(Context.freeze(ds,56,'short'),[0,55]);self.assertEqual(old.facts['value'],new.facts['value']);self.assertEqual(old.facts['selected_pivots'],new.facts['selected_pivots'])

    def test_expected_parent_is_still_rejected(self):
        with self.assertRaises(ValueError):m.assess(Context.freeze(dataset(),56,'long',[0,55]))
