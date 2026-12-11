"""Replace split LK assembly in current14, before original prerequisite gates."""
from contextlib import contextmanager
from unittest.mock import patch
from . import lk_ab_partial_runtime as split,dl_feature_scope_benchmark as point_runtime
from .lk_c_evidence import evaluate as evaluate_C,should_veto
from .lk_joint_grade import evaluate
from .lk_partial import observe
from .lk_saved_candidate import FixedGrade
from .ty_classifier import point as original_point,TYHead
from .research_runtime_v14 import predict as original_predict
import v5_joint_replay as joint


def proposed_grade(raw,AB,C,proposal):
    if proposal['grade'] is not None:return proposal['grade']
    grade=split.pick(AB,raw)
    return 'C' if should_veto({'lk':grade},C) else grade


def assemble(record,bundle,old_score,dl_override=None):
    raw=old_score(record,bundle,dl_override)
    grade=proposed_grade(raw['lk'],record['LK_AB15_evidence'],record['LK_C_evidence'],record['LK_joint15_evidence'])
    if grade==raw['lk']:return raw
    changed={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(grade)}}
    return old_score(record,changed,dl_override)


class JointRuntime:
    def __init__(self,model):self.model=model;self.calls=[]

    @contextmanager
    def candidate_scope(self,AB_head,policy,C_head):
        if policy!='partial15':raise ValueError('Fixed current partial15 policy required')
        old_features=joint.case_features;old_score=joint.score_entry
        def features(ds,at,side,keys):
            r=old_features(ds,at,side,keys);obs=observe(ds,at,side)
            r['LK_AB15_observation']=obs;r['LK_AB15_evidence']=split.evaluate(obs,AB_head,policy)
            r['LK_C_evidence']=evaluate_C(obs,C_head);r['LK_joint15_evidence']=evaluate(obs,self.model)
            self.calls.append(dict(input_sha=r['sha'],at=at,side=side,observation=obs,proposal=r['LK_joint15_evidence']))
            return r
        def score(record,bundle,dl_override=None):return assemble(record,bundle,old_score,dl_override)
        with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield

    @contextmanager
    def bindings(self):
        with patch.object(split,'candidate_scope',self.candidate_scope),patch.object(point_runtime,'AB_scope',self.candidate_scope):yield


def point(dataset,at,side,bundle,model):
    runtime=JointRuntime(model)
    with runtime.bindings():r,f=original_point(dataset,at,side,bundle.previous.previous,TYHead(bundle.TY_model,'prior11'))
    assert len(runtime.calls)==1
    r.update(lk_AB15_observation=f['LK_AB15_observation'],lk_AB15_evidence=f['LK_AB15_evidence'],lk_C_evidence=f['LK_C_evidence'],
        lk_joint15_evidence=f['LK_joint15_evidence'],lk_evidence_roles='Joint proposal if qualified; original AB/C are exact fallback evidence, not necessarily applied.')
    return r,f


def predict(snapshot,bundle,model):
    runtime=JointRuntime(model)
    with runtime.bindings():result=original_predict(snapshot,bundle)
    assert len(runtime.calls)==1
    return {**result,'lk_joint15_input_calls':runtime.calls}
