import unittest
from unittest.mock import patch
import numpy as np
from .lk_partial import FEATURES
from .lk_joint_grade import evaluate
from .lk_joint_runtime import proposed_grade,assemble,JointRuntime
from . import lk_ab_partial_runtime as split,dl_feature_scope_benchmark as point_runtime
from v3_entry_events import gated
import v5_joint_replay as joint


class Head:
    n_features_in_=15
    def __init__(self,classes=('A','B','C'),p=(.7,.2,.1)):self.classes_=np.asarray(classes);self.p=p
    def predict_proba(self,X):return np.tile(self.p,(len(X),1))


class JointLKTest(unittest.TestCase):
    def observation(self):return dict(facts=dict.fromkeys(FEATURES,0.))

    def test_joint_string_grade_and_exact_confidence_boundary(self):
        e=evaluate(self.observation(),Head(p=(.65,.2,.15)));self.assertEqual(e['grade'],'A')
        self.assertIsNone(evaluate(self.observation(),Head(p=(.64,.21,.15)))['grade'])

    def test_missing_and_unsupported_class_are_not_default_C(self):
        self.assertIsNone(evaluate(None,Head())['grade'])
        e=evaluate(self.observation(),Head(classes=('A','B'),p=(.3,.7)))
        self.assertEqual(e['grade'],'B');self.assertNotIn('S',e['classes'])
        self.assertIsNone(evaluate(self.observation(),None)['grade'])

    def test_boolean_role_bad_mask_and_nonfinite_facts_rejected(self):
        with self.assertRaises(ValueError):evaluate(self.observation(),Head(classes=(False,True),p=(.5,.5)))
        for value in (2.,float('nan')):
            obs=self.observation();obs['facts']['local_pullback_present']=value
            with self.assertRaises(ValueError):evaluate(obs,Head())

    def test_qualified_joint_may_replace_rawC_and_rawS_without_GT_branch(self):
        AB=dict(grade='B');C=dict(confirmed_C=True)
        self.assertEqual(proposed_grade('C',AB,C,dict(grade='A')),'A')
        self.assertEqual(proposed_grade('S',AB,C,dict(grade='B')),'B')
        self.assertEqual(proposed_grade('C',AB,C,dict(grade=None)),'C')
        self.assertEqual(proposed_grade('S',AB,C,dict(grade=None)),'S')

    def test_letter_is_injected_before_real_prerequisite_gates(self):
        record=dict(LK_AB15_evidence={'grade':None},LK_C_evidence={'confirmed_C':False},LK_joint15_evidence={'grade':'A'})
        def old_score(r,b,override=None):
            return gated(dict(dl=override or 'C',pt='A',lk=b['grades']['lk'].predict([[0.]])[0],sf='1st',ty='A',dn='S'))
        from .lk_saved_candidate import FixedGrade
        b=dict(grades={'lk':FixedGrade('C')})
        self.assertEqual(assemble(record,b,old_score)['lk'],'不适用')
        self.assertEqual(assemble(record,b,old_score,'S')['lk'],'A')
        record['LK_joint15_evidence']['grade']='C'
        self.assertEqual(assemble(record,b,old_score,'S')['ty'],'不适用')

    def test_scoped_factories_restore_on_error(self):
        original=split.candidate_scope;alias=point_runtime.AB_scope;features=joint.case_features;score=joint.score_entry
        rt=JointRuntime(None)
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with rt.bindings(),rt.candidate_scope(object(),'partial15',object()):raise RuntimeError('sentinel')
        self.assertIs(split.candidate_scope,original);self.assertIs(point_runtime.AB_scope,alias)
        self.assertIs(joint.case_features,features);self.assertIs(joint.score_entry,score)


if __name__=='__main__':unittest.main()
