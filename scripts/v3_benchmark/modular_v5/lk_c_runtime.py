"""Add independent LK C evidence after the frozen A/B adapter."""
from contextlib import contextmanager
from unittest.mock import patch
from .research_runtime_v4 import predict as original_predict
from .lk_posthead import candidate_scope as AB_scope
from .lk_partial import observe
from .lk_saved_candidate import FixedGrade
from .lk_c_evidence import evaluate,should_veto
import v5_joint_replay as joint


@contextmanager
def candidate_scope(AB_head,kernel,C_head):
    with AB_scope(AB_head,kernel):
        old_features=joint.case_features;old_score=joint.score_entry
        def features(ds,at,side,keys):
            r=old_features(ds,at,side,keys);obs=observe(ds,at,side);r['LK_C_observation']=obs;r['LK_C_evidence']=evaluate(obs,C_head);return r
        def score(record,bundle,dl_override=None):
            old=old_score(record,bundle,dl_override)
            if not should_veto(old,record['LK_C_evidence']):return old
            altered={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade('C')}}
            return old_score(record,altered,dl_override)
        with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield


def predict(snapshot,bundle,C_head):
    calls=[]
    with candidate_scope(bundle.lk_model,bundle.lk_kernel,C_head):
        old=joint.case_features
        def measured(ds,at,side,keys):
            r=old(ds,at,side,keys);calls.append(dict(at=at,side=side,input_sha=r['sha'],evidence=r['LK_C_evidence']));return r
        with patch.object(joint,'case_features',measured):result=original_predict(snapshot,bundle.previous)
    assert len(calls)==1 and (calls[0]['at'],calls[0]['side'],calls[0]['input_sha'])==(result['bar'],result['direction'],result['entry_sha'])
    return {**result,'lk_C_input_calls':calls,'research_variant':'LK_independent_C_evidence_trial'}
