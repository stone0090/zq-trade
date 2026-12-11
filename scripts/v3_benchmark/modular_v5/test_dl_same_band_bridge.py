import unittest
from copy import deepcopy
from unittest.mock import Mock
import numpy as np
from .contracts import Context,ModuleResult
from .dl_same_band_bridge import measure,BridgeHead,candidate_scope
from . import dl_preserved_veto


def fixture():
    bars=[dict(Open=95.,High=96.,Low=94.,Close=95.,time=str(i)) for i in range(161)]
    for i in [30,110,140]:bars[i].update(Open=99.,High=100.,Low=98.,Close=99.)
    ds=dict(symbol='SYN',period='1h',bars=bars,cutoff='160');ctx=Context.freeze(ds,151,'long')
    obj=ModuleResult('pt',ctx.key,'fixture','measured',dict(launch_hypothesis=151,selected_center=100.,selected_band=[99.5,100.5],unit=1.),dict(parent=[90,150])).validate(ctx)
    return ds,ctx,obj


class BridgeTest(unittest.TestCase):
    def test_bridge_counts_history_without_claiming_a_start(self):
        ds,ctx,obj=fixture();r=measure(ctx,obj);self.assertTrue(r.facts['policies']['close_bridge']['supports_bridge']);self.assertEqual(r.facts['policies']['close_bridge']['old_pivots'],[30]);self.assertEqual(r.facts['independent_accumulation'],'not_certified');self.assertIsNone(r.grade)
        ds['bars'][160]['Close']=9999;self.assertEqual(r,measure(Context.freeze(ds,151,'long'),obj))
    def test_failed_open_gap_is_separate_from_retained_body(self):
        ds,_,_=fixture();ds['bars'][30]['Open']=101;ctx=Context.freeze(ds,151,'long');obj=ModuleResult('pt',ctx.key,'fixture','measured',dict(launch_hypothesis=151,selected_center=100.,selected_band=[99.5,100.5],unit=1.),dict(parent=[90,150]));r=measure(ctx,obj);self.assertTrue(r.facts['policies']['close_bridge']['supports_bridge']);self.assertFalse(r.facts['policies']['body_bridge']['supports_bridge'])
    def test_no_recent_reaction_or_no_old_reaction_does_not_bridge(self):
        for peaks in [[10,20,30],[110,120,140]]:
            ds,_,_=fixture()
            for b in ds['bars']:b.update(Open=95.,High=96.,Low=94.,Close=95.)
            for i in peaks:ds['bars'][i].update(Open=99.,High=100.,Low=98.,Close=99.)
            ctx=Context.freeze(ds,151,'long');obj=ModuleResult('pt',ctx.key,'fixture','measured',dict(launch_hypothesis=151,selected_center=100.,selected_band=[99.5,100.5],unit=1.),dict(parent=[0,150]));self.assertFalse(measure(ctx,obj).facts['policies']['close_bridge']['supports_bridge'])
    def test_affine_and_mirrored_fixed_object(self):
        ds,ctx,obj=fixture();old=measure(ctx,obj)
        for mode in ['affine','mirror']:
            data=deepcopy(ds)
            for b in data['bars']:
                if mode=='affine':
                    for k in ['Open','High','Low','Close']:b[k]=3*b[k]+200
                else:b.update(Open=300-b['Open'],High=300-b['Low'],Low=300-b['High'],Close=300-b['Close'])
            c=Context.freeze(data,151,'long' if mode=='affine' else 'short');facts=dict(obj.facts);facts.update(selected_center=500. if mode=='affine' else 200.,selected_band=[498.5,501.5] if mode=='affine' else [199.5,200.5],unit=3. if mode=='affine' else 1.);p=ModuleResult('pt',c.key,'fixture','measured',facts,obj.spans);r=measure(c,p);self.assertEqual(r.facts['policies'],old.facts['policies'])
    def test_guard_never_upgrades_old_C_and_missing_facts_fail_closed(self):
        old=Mock(classes_=np.array(['C','S']),predict=Mock(return_value=np.array(['C','S'])));new=Mock(classes_=np.array(['C','S']),predict=Mock(return_value=np.array(['S','C'])));state={};h=BridgeHead(old,new,state,'close_bridge')
        with self.assertRaises(ValueError):h.predict([[0]])
        _,ctx,obj=fixture();state['result']=measure(ctx,obj);np.testing.assert_array_equal(h.predict([[0]]),['C','S']);state['result']=ModuleResult('dl',ctx.key,'missing','missing_evidence',{},{});np.testing.assert_array_equal(h.predict([[0]]),['C','C'])
        before=dl_preserved_veto.RetainedCHead
        with self.assertRaises(RuntimeError):
            with candidate_scope(None,'close_bridge'):raise RuntimeError('restore')
        self.assertIs(dl_preserved_veto.RetainedCHead,before)
