import unittest
from unittest.mock import patch
from contextlib import nullcontext
import numpy as np
from .contracts import Context
from .lk_partial import FEATURES
from .lk_c_evidence import evaluate,assess,should_veto
from . import lk_c_runtime as runtime
from .test_lk_observation import dataset
from v3_entry_events import gated
import v5_joint_replay as joint


class Model:
    classes_=np.asarray([False,True])
    def __init__(self,p):self.p=p
    def predict_proba(self,X):return np.asarray([[1-self.p,self.p] for _ in X])


class CEvidenceTest(unittest.TestCase):
    def test_partial15_name_and_boolean_model_schema_are_checked(self):
        obs={'facts':dict.fromkeys(FEATURES,0.)};self.assertTrue(evaluate(obs,Model(.8))['confirmed_C'])
        with self.assertRaises(ValueError):evaluate({'facts':dict.fromkeys(range(15),0.)},Model(.8))
        bad=Model(.8);bad.classes_=np.asarray(['A','B'])
        with self.assertRaises(ValueError):evaluate(obs,bad)
    def test_missing_parent_never_defaults_to_C(self):
        r=assess(Context.freeze(dataset(range(45)),44,'long'),Model(.99));self.assertEqual(r.status,'missing_evidence');self.assertIsNone(r.grade)
    def test_missing_local_pullback_does_not_itself_assert_C(self):
        ds=dataset([10-i*.1 for i in range(20)]+[8+i*.2 for i in range(12)]);ctx=Context.freeze(ds,31,'long',[0,31]);r=assess(ctx,Model(.2))
        self.assertEqual(r.facts['observation']['facts']['local_pullback_present'],0.);self.assertEqual(r.status,'measured');self.assertIsNone(r.grade)
        self.assertEqual(assess(ctx,Model(.9)).grade,'C')
    def test_true_C_branch_uses_actual_downstream_gates(self):
        obs={'facts':dict.fromkeys(FEATURES,0.)};initial=dict(dl='S',pt='A',lk='A',sf='2nd',ty='A',dn='S')
        def score(record,bundle,dl_override=None):
            head=bundle['grades'].get('lk');return gated({**initial,'lk':head.predict([[]])[0] if head else 'A'})
        with patch.object(runtime,'AB_scope',return_value=nullcontext()),patch.object(joint,'case_features',return_value={}),patch.object(joint,'score_entry',score),patch.object(runtime,'observe',return_value=obs):
            with runtime.candidate_scope(None,None,Model(.9)):
                record=joint.case_features({},0,'long',[]);r=joint.score_entry(record,{'grades':{}})
        self.assertEqual(r['lk'],'C');self.assertTrue(all(r[k]=='不适用' for k in ['sf','ty','dn']));self.assertEqual(r['pt'],'A')
    def test_backoff_and_binding_restoration_on_rejected_inference(self):
        for grade in ['S','C','不适用','待定']:self.assertFalse(should_veto({'lk':grade},{'confirmed_C':True}))
        old_features=joint.case_features;old_score=joint.score_entry
        with patch.object(runtime,'original_predict',side_effect=ValueError('rejected')):
            bundle=type('Bundle',(),dict(lk_model=None,lk_kernel=None,previous=None))()
            with self.assertRaises(ValueError):runtime.predict({},bundle,Model(.9))
        self.assertIs(joint.case_features,old_features);self.assertIs(joint.score_entry,old_score)
