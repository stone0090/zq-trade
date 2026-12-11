"""Single added gap-composition input, with the same LK score-entry policy."""
from contextlib import contextmanager
from unittest.mock import patch
from .research_runtime_v4 import predict as original_predict
from .lk_saved_candidate import observe,pick,FixedGrade
from .lk_posthead import enrich
from .lk_gap_transport import append
import v5_joint_replay as joint


@contextmanager
def candidate_scope(head,kernel):
    original_features=joint.case_features;original_score=joint.score_entry
    def features(ds,at,side,keys):
        r=original_features(ds,at,side,keys)
        r['gap_LK_observation']=append(enrich(observe(ds,at,side,kernel),ds['bars'][:at+1],side),ds['bars'][:at+1])
        return r
    def score(record,bundle,dl_override=None):
        old=original_score(record,bundle,dl_override);new=pick(head,record['gap_LK_observation'],old['lk'])
        if new==old['lk']:return old
        return original_score(record,{**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(new)}},dl_override)
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield


def predict(snapshot,bundle,head,kernel):
    calls=[]
    with candidate_scope(head,kernel):
        original=joint.case_features
        def measured(ds,at,side,keys):
            r=original(ds,at,side,keys);obs=r['gap_LK_observation'];calls.append(dict(at=at,side=side,input_sha=r['sha'],gap_transport=obs['gap_transport'] if obs else None));return r
        with patch.object(joint,'case_features',measured):result=original_predict(snapshot,bundle)
    assert len(calls)==1 and (calls[0]['at'],calls[0]['side'],calls[0]['input_sha'])==(result['bar'],result['direction'],result['entry_sha'])
    return {**result,'lk_input_calls':calls,'research_variant':'LK14_plus_gap_transport_trial'}
