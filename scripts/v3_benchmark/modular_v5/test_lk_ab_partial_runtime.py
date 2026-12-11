import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from . import lk_ab_partial_runtime as runtime
from .lk_partial import FEATURES
from .test_lk_c_evidence import Model as CModel
from v3_entry_events import gated
import v5_joint_replay as joint


class ABModel:
    classes_=np.asarray(['A','B'])
    def __init__(self,p=.8):self.p=p
    def predict_proba(self,X):return np.asarray([[self.p,1-self.p] for _ in X])


class ABPartialContractTest(unittest.TestCase):
    def observation(self,present):
        return {'facts':{**dict.fromkeys(FEATURES,0.),'local_pullback_present':float(present)}}
    def test_missing_local_is_policy_not_zero_measured_retracement(self):
        obs=self.observation(False)
        self.assertIsNone(runtime.evaluate(obs,ABModel(),'complete15')['grade'])
        self.assertEqual(runtime.evaluate(obs,ABModel(),'partial15')['grade'],'A')
        self.assertEqual(runtime.evaluate(self.observation(True),ABModel(),'complete15')['grade'],'A')
    def test_missing_parent_and_uncertain_evidence_back_off(self):
        for policy in runtime.POLICIES:
            self.assertIsNone(runtime.evaluate(None,ABModel(),policy)['grade'])
            e=runtime.evaluate(self.observation(True),ABModel(.6),policy)
            self.assertIsNone(e['grade']);self.assertEqual(runtime.pick(e,'B'),'B')
    def test_bool_C_model_named_schema_and_policy_are_checked(self):
        with self.assertRaisesRegex(ValueError,'string A/B'):runtime.evaluate(None,CModel(.8),'partial15')
        with self.assertRaises(ValueError):runtime.evaluate({'facts':dict.fromkeys(range(15),0.)},ABModel(),'partial15')
        with self.assertRaises(ValueError):runtime.evaluate(None,ABModel(),'arbitrary')
        obs=self.observation(True);obs['facts']['local_pullback_present']=.5
        with self.assertRaises(ValueError):runtime.evaluate(obs,ABModel(),'partial15')
    def test_raw_C_S_and_unscored_never_overridden(self):
        evidence=runtime.evaluate(self.observation(True),ABModel(),'partial15')
        for old in ['C','S','不适用','待定']:self.assertEqual(runtime.pick(evidence,old),old)
    def test_C_veto_keeps_actual_downstream_gates(self):
        initial=dict(dl='S',pt='A',lk='B',sf='2nd',ty='A',dn='S')
        def score(record,bundle,dl_override=None):
            head=bundle['grades'].get('lk');return gated({**initial,'lk':head.predict([[]])[0] if head else 'B'})
        for probability,expected in [(.2,'A'),(.9,'C')]:
            with patch.object(joint,'case_features',return_value={}),patch.object(joint,'score_entry',score),patch.object(runtime,'observe',return_value=self.observation(False)):
                with runtime.candidate_scope(ABModel(),'partial15',CModel(probability)):
                    r=joint.score_entry(joint.case_features({},0,'long',[]),{'grades':{}})
            self.assertEqual(r['lk'],expected);self.assertEqual(r['pt'],'A')
            if expected=='C':self.assertTrue(all(r[k]=='不适用' for k in ['sf','ty','dn']))
    def test_exception_restores_scope(self):
        old_features=joint.case_features;old_score=joint.score_entry
        b=SimpleNamespace(C_model=CModel(.8),previous=SimpleNamespace(previous=object()))
        with patch.object(runtime,'original_predict',side_effect=ValueError('rejected')):
            with self.assertRaises(ValueError):runtime.predict({},b,ABModel(),'partial15')
        self.assertIs(joint.case_features,old_features);self.assertIs(joint.score_entry,old_score)
