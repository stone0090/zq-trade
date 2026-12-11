import unittest
from copy import deepcopy
from dataclasses import replace
import numpy as np
from .contracts import Context,ModuleResult
from .pt_price_event_roles import measure


class PriceEventRolesTest(unittest.TestCase):
    def fixture(self,last,side='long'):
        bars=[dict(time=str(i),Open=9.,High=9.5,Low=8.8,Close=9.1) for i in range(3)]
        bars.append(dict(time='3',**last));ctx=Context.freeze(dict(bars=bars,cutoff='3'),3,side)
        obj=ModuleResult('pt',ctx.key,'test','measured',dict(selected_center=9.9,selected_band=[9.8,10.],unit=.5,launch_hypothesis=3),dict(parent=[0,2]))
        return ctx,obj

    def test_gap_reaches_without_body_or_intrabar_touch(self):
        ctx,obj=self.fixture(dict(Open=10.2,High=10.5,Low=10.1,Close=10.4))
        r=measure(ctx,obj).facts
        self.assertTrue(r['range_reached_band']);self.assertEqual(r['event_window']['gap_above_entire_band'],[3])
        self.assertEqual(r['event_window']['range_touch'],[]);self.assertEqual(r['event_window']['body_cross_center'],[])

    def test_wick_contact_is_distinct_from_directional_body(self):
        ctx,obj=self.fixture(dict(Open=9.4,High=10.2,Low=9.3,Close=9.5))
        f=measure(ctx,obj).facts
        self.assertEqual(f['event_window']['range_touch'],[3]);self.assertEqual(f['event_window']['body_cross_center'],[])
        self.assertEqual(f['strict_legacy_range_reach_center'],[3])

    def test_mirror_and_positive_affine_preserve_event_roles(self):
        ctx,obj=self.fixture(dict(Open=9.4,High=10.4,Low=9.3,Close=10.2));original=measure(ctx,obj).facts
        for a,b,side in [(7.,100.,'long'),(-1.,20.,'short')]:
            ds=deepcopy(ctx.dataset)
            for bar in ds['bars']:
                o,h,l,c=[bar[k] for k in ('Open','High','Low','Close')]
                bar.update(Open=a*o+b,Close=a*c+b,High=max(a*h+b,a*l+b),Low=min(a*h+b,a*l+b))
            changed=Context.freeze(ds,3,side);fields={**obj.facts,'selected_center':a*9.9+b,'selected_band':sorted([a*9.8+b,a*10+b]),'unit':abs(a)*.5}
            transformed=ModuleResult('pt',changed.key,'test','measured',fields,dict(parent=[0,2]));actual=measure(changed,transformed).facts
            for key in ('event_window','current_bar','range_reached_band','range_reached_center','strict_legacy_body_cross_center','strict_legacy_range_reach_center'):self.assertEqual(actual[key],original[key])
            self.assertAlmostEqual(actual['band_floor_above_event_extreme_units'],original['band_floor_above_event_extreme_units'])

    def test_future_bars_cannot_enter_measurement(self):
        ctx,obj=self.fixture(dict(Open=9.4,High=9.5,Low=9.3,Close=9.4));ds=deepcopy(ctx.dataset)
        ds['bars'].append(dict(time='4',Open=9.,High=100.,Low=8.,Close=99.))
        closed=Context.freeze(ds,3,'long');self.assertEqual(measure(ctx,obj).facts,measure(closed,obj).facts)
        with self.assertRaises(ValueError):measure(replace(ctx,dataset=ds),obj)

    def test_missing_object_remains_missing_and_reference_bounds_rejected(self):
        ctx,obj=self.fixture(dict(Open=9.4,High=9.5,Low=9.3,Close=9.4))
        missing=ModuleResult('pt',ctx.key,'test','missing_evidence',dict(reason='no_parent'),{})
        self.assertEqual(measure(ctx,missing).status,'missing_evidence')
        with self.assertRaises(ValueError):measure(replace(ctx,parent=(0,2)),obj)


if __name__=='__main__':unittest.main()
