import unittest
from copy import deepcopy
from unittest.mock import Mock
import numpy as np
from .contracts import Context,ModuleResult
from .lk_partial import FEATURES as OLD
from .lk_market_price import measure,BoundHead,FEATURES,candidate_scope
from . import lk_ab_partial_runtime


def fixture():
    bars=[dict(Open=50+i/100,High=51+i/100,Low=49+i/100,Close=50.2+i/100,time=str(i)) for i in range(90)];ctx=Context.freeze(dict(symbol='SYN',period='1h',bars=bars,cutoff='89'),79,'long');old=dict(span=[10,78],head=30,facts=dict.fromkeys(OLD,1.));obj=ModuleResult('pt',ctx.key,'actual','measured',dict(selected_center=51.,selected_band=[50.8,51.2],unit=2.,launch_hypothesis=79),dict(parent=[10,79],price_window=[10,78],reaction_window=[10,78])).validate(ctx);return ctx,old,obj


class MarketPriceTest(unittest.TestCase):
    def test_old_facts_unchanged_and_no_expected_parent(self):
        c,o,p=fixture();r=measure(c,o,p);self.assertEqual(tuple(r.facts['observation']['facts']),FEATURES);self.assertEqual({k:r.facts['observation']['facts'][k] for k in OLD},o['facts']);self.assertIsNone(r.grade)
        with self.assertRaises(ValueError):measure(Context.freeze(c.dataset,c.at,c.side,[10,78]),o,p)
        bad={**o,'span':[11,78]}
        with self.assertRaises(ValueError):measure(c,bad,p)
    def test_missing_price_is_explicit_and_never_new_model_input(self):
        c,o,_=fixture();missing=ModuleResult('pt',c.key,'missing','missing_evidence',{},{});r=measure(c,o,missing);self.assertFalse(r.facts['price_available']);self.assertEqual(r.facts['observation']['facts']['pt_context_present'],0.)
        old=Mock(classes_=np.array(['A','B']),predict_proba=Mock(return_value=np.array([[.2,.8]])));new=Mock(classes_=np.array(['A','B']),n_features_in_=22);head=BoundHead(new,old,dict(result=r,old_observation=o));np.testing.assert_array_equal(head.predict_proba([list(o['facts'].values())]),[[.2,.8]]);new.predict_proba.assert_not_called()
    def test_affine_mirror_and_closed_future_invariance(self):
        c,o,p=fixture();original=measure(c,o,p);extra=list(original.facts['observation']['facts'].values())[15:]
        for mode in ['affine','mirror']:
            ds=deepcopy(c.dataset)
            for b in ds['bars']:
                if mode=='affine':
                    for k in ['Open','High','Low','Close']:b[k]=b[k]*3+100
                else:b.update(Open=200-b['Open'],High=200-b['Low'],Low=200-b['High'],Close=200-b['Close'])
            ctx=Context.freeze(ds,c.at,'long' if mode=='affine' else 'short');f={**p.facts,'selected_center':253. if mode=='affine' else 149.,'selected_band':[252.4,253.6] if mode=='affine' else [148.8,149.2],'unit':6. if mode=='affine' else 2.};obj=ModuleResult('pt',ctx.key,'actual','measured',f,p.spans);r=measure(ctx,o,obj);np.testing.assert_allclose(list(r.facts['observation']['facts'].values())[15:],extra,rtol=1e-8,atol=1e-8)
        ds=deepcopy(c.dataset);ds['bars'].append({**ds['bars'][-1],'time':'FUTURE','Close':9999});self.assertEqual(original,measure(Context.freeze(ds,c.at,c.side),o,p))
    def test_head_binds_only_its_actual_observation_and_scope_restores(self):
        c,o,p=fixture();r=measure(c,o,p);old=Mock(classes_=np.array(['A','B']));new=Mock(classes_=np.array(['A','B']),n_features_in_=22,predict_proba=Mock(return_value=np.array([[.8,.2]])));head=BoundHead(new,old,{});
        with self.assertRaises(ValueError):head.predict_proba([list(o['facts'].values())])
        head.state.update(result=r,old_observation=o);head.predict_proba([list(o['facts'].values())]);self.assertEqual(np.asarray(new.predict_proba.call_args.args[0]).shape,(1,22))
        with self.assertRaises(AssertionError):head.predict_proba(np.zeros((1,15)))
        before=lk_ab_partial_runtime.observe
        with self.assertRaises(RuntimeError):
            with candidate_scope(None,{}):raise RuntimeError('restore')
        self.assertIs(lk_ab_partial_runtime.observe,before)
