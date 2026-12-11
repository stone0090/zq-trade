import unittest
from .contracts import Context
from .pt_retained_witness import assess


class RetainedWitnessTest(unittest.TestCase):
    def dataset(self,count=3):
        values=[]
        for _ in range(count):
            values.extend([(9.4,9.5,9.3,9.4),(9.5,9.6,9.4,9.5),
                           (9.8,10.6,9.7,9.95),(9.3,9.4,9.1,9.2),(9.4,9.5,9.3,9.4)])
        values.append((10.2,10.5,10.1,10.4))
        return dict(symbol='TEST',bars=[dict(time=str(i),Open=o,High=h,Low=l,Close=c) for i,(o,h,l,c) in enumerate(values)])

    def test_three_retained_overshoots_support_same_selected_object(self):
        ds=self.dataset();at=len(ds['bars'])-1
        r=assess(Context.freeze(ds,at,'long',(0,at-1),at),10.)
        self.assertEqual(r['pivots'],[2,7,12])
        self.assertIsNone(assess(Context.freeze(ds,at,'long',(0,at-1),at),12.))

    def test_close_beyond_resets_prior_tests(self):
        ds=self.dataset();ds['bars'][4].update(Open=10.2,High=10.5,Low=10.1,Close=10.4)
        at=len(ds['bars'])-1
        self.assertIsNone(assess(Context.freeze(ds,at,'long',(0,at-1),at),10.))

    def test_launch_does_not_supply_third_test(self):
        ds=self.dataset(2);at=len(ds['bars'])-1
        self.assertIsNone(assess(Context.freeze(ds,at,'long',(0,at-1),at),10.))

    def test_launch_must_reach_object(self):
        ds=self.dataset();at=len(ds['bars'])-1;ds['bars'][at].update(Open=9.2,High=9.5,Low=9.,Close=9.4)
        self.assertIsNone(assess(Context.freeze(ds,at,'long',(0,at-1),at),10.))

    def test_actual_band_excludes_a_lower_non_target_touch(self):
        ds=self.dataset();ds['bars'][2].update(High=9.95,Close=9.9)
        at=len(ds['bars'])-1;ctx=Context.freeze(ds,at,'long',(0,at-1),at)
        self.assertIsNone(assess(ctx,10.,[9.98,10.02],0))

    def test_close_tolerance_is_distinct_from_touch_band(self):
        ds=self.dataset()
        for i in (2,7,12):ds['bars'][i]['Close']=10.03
        at=len(ds['bars'])-1;ctx=Context.freeze(ds,at,'long',(0,at-1),at)
        self.assertIsNone(assess(ctx,10.,[9.98,10.02],0))
        self.assertEqual(assess(ctx,10.,[9.98,10.02],.25)['pivots'],[2,7,12])
