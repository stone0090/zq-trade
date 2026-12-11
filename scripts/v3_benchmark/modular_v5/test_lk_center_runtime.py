import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from .lk_head_center_shift import FEATURES
from .lk_center_runtime import Bound16Head,candidate_scope
from . import lk_ab_partial_runtime as AB_runtime


class Head:
    def __init__(self,width,classes=('A','B')):self.n_features_in_=width;self.classes_=np.asarray(classes);self.inputs=[]
    def predict_proba(self,X):self.inputs.append(np.asarray(X));return np.tile([.4,.6],(len(X),1))


class CenterRuntimeTest(unittest.TestCase):
    def fixture(self,status='measured'):
        old=Head(15);new=Head(16);obs=dict(facts=dict(zip(FEATURES[:15],range(15))));aug=dict(facts={**obs['facts'],FEATURES[-1]:.2})
        state=dict(context_key='current',old_observation=obs,result=SimpleNamespace(status=status,context_key='current',facts={'observation':aug}))
        return old,new,state

    def test_exact_owned15_input_routes_to16(self):
        old,new,state=self.fixture();head=Bound16Head(new,old,state);head.predict_proba([list(state['old_observation']['facts'].values())])
        self.assertEqual(new.inputs[0].shape,(1,16));self.assertEqual(new.inputs[0][0,-1],.2);self.assertEqual(len(old.inputs),0)

    def test_unavailable_new_fact_explicitly_falls_back(self):
        old,new,state=self.fixture('missing_evidence');head=Bound16Head(new,old,state);head.predict_proba([list(state['old_observation']['facts'].values())])
        self.assertEqual(len(old.inputs),1);self.assertEqual(len(new.inputs),0)

    def test_unmeasured_foreign_context_or_wrong_classes_rejected(self):
        old,new,state=self.fixture()
        with self.assertRaises(ValueError):Bound16Head(Head(22),old,state)
        with self.assertRaises(ValueError):Bound16Head(Head(16,classes=(False,True)),old,state)
        with self.assertRaises(ValueError):Bound16Head(new,old,{}).predict_proba([[0.]*15])
        state['context_key']='foreign'
        with self.assertRaises(ValueError):Bound16Head(new,old,state).predict_proba([list(state['old_observation']['facts'].values())])

    def test_old_input_cannot_be_substituted_and_scope_restores(self):
        old,new,state=self.fixture();head=Bound16Head(new,old,state)
        with self.assertRaises(AssertionError):head.predict_proba([[0.]*15])
        original=AB_runtime.observe
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with candidate_scope({},[]):raise RuntimeError('sentinel')
        self.assertIs(AB_runtime.observe,original)


if __name__=='__main__':unittest.main()
