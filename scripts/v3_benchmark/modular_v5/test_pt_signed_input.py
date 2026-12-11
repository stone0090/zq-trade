import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from .contracts import Context,ModuleResult
from . import pt_signed_input as module
from .pt_signed_grade import assess
from .test_lk_observation import dataset


class Selector:
    def predict(self,X):return np.arange(len(X),dtype=float)


class Head:
    classes_=np.asarray(['A','B'])
    def predict_proba(self,X):return np.asarray([[.8,.2] for _ in X])


class SignedPTInputTest(unittest.TestCase):
    def context(self,side='short'):
        return Context.freeze(dataset(10+np.sin(np.arange(120))),119,side)
    def test_long_is_exact_frozen_producer_delegation(self):
        p=module.SignedPTInputProducer();ctx=self.context('long');sentinel=object();selector=object()
        with patch.object(p.original,'produce',return_value=sentinel) as call:
            self.assertIs(p.produce(ctx,selector,'legacy','legacy'),sentinel)
        call.assert_called_once_with(ctx,selector,'legacy','legacy')
    def test_short_uses_original_parent_and_maps_price_coordinates_back(self):
        p=module.SignedPTInputProducer();ctx=self.context();selector=Selector();parent=[10,100];structure=dict(main=parent,rear=None)
        option=dict(center=-9.5,coords=[20,40,80],x=list(range(22)),grade_features=list(range(35)))
        def pair(ds,key,**kwargs):
            self.assertEqual(key,'119_long');self.assertEqual(kwargs,dict(parent=parent,wick=True))
            for a,b in zip(ctx.dataset['bars'],ds['bars']):
                self.assertEqual(b['High'],-a['Low']);self.assertEqual(b['Low'],-a['High']);self.assertEqual(b['Close'],-a['Close'])
            return ([option],.5)
        with patch.object(module,'analyze',return_value=dict(structure=structure)) as analyze,patch.object(module,'select',return_value=(structure,dict(status='unchanged'))) as select,patch.object(module,'prepare_expanded',side_effect=pair),patch.object(module,'facts',return_value=[0.]*21),patch.object(module,'auto_band',return_value=(-10.,-9.)):
            r=p.produce(ctx,selector);g=assess(ctx,p,selector,Head())
        self.assertEqual(analyze.call_args.args[1],'short');self.assertEqual(select.call_args.args[1],'short')
        self.assertEqual(r.facts['selected_center'],9.5);self.assertEqual(r.facts['selected_band'],[9.,10.]);self.assertEqual(len(r.facts['vector']),66);self.assertEqual(r.spans['parent_hypothesis'],parent);self.assertEqual(g.grade,'A')
    def test_missing_parent_does_not_fabricate_price_object(self):
        with patch.object(module,'analyze',return_value=dict(structure=dict(main=None,rear=None))),patch.object(module,'prepare_expanded') as prepare:
            r=module.SignedPTInputProducer().produce(self.context(),Selector(),'legacy')
        self.assertEqual(r.status,'missing_evidence');self.assertEqual(r.facts['reason'],'missing_parent');prepare.assert_not_called()
    def test_expected_coordinates_and_bad_modes_are_rejected(self):
        p=module.SignedPTInputProducer();ds=self.context().dataset
        with patch.object(module,'analyze') as analyze:
            for ctx in [Context.freeze(ds,119,'short',[0,118]),Context.freeze(ds,119,'short',launch=118)]:
                with self.assertRaises(ValueError):p.produce(ctx,Selector())
            with self.assertRaises(ValueError):p.produce(self.context(),Selector(),pool_mode='reference')
        analyze.assert_not_called()
    def test_grade_model_class_schema_is_explicit(self):
        ctx=self.context();r=ModuleResult('pt',ctx.key,'fixture','measured',{'vector':[0.]*66},{})
        with self.assertRaises(ValueError):assess(ctx,SimpleNamespace(produce=lambda *a:r),Selector(),SimpleNamespace(classes_=np.asarray(['S','C'])))
