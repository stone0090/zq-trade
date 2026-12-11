"""Independent A/B partial15 evidence, followed by the fixed C veto.

Availability is an explicit policy. Missing local facts are masked observations,
not certified shoulder coordinates or zero measured retracement.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .lk_partial import FEATURES, observe
from .lk_c_evidence import evaluate as evaluate_C, should_veto
from .lk_saved_candidate import FixedGrade
from .research_runtime_v4 import predict as original_predict
import v5_joint_replay as joint

POLICIES=('complete15','partial15')


def evaluate(observation,head,policy):
    if policy not in POLICIES:raise ValueError('Unknown A/B availability policy')
    classes=np.asarray(head.classes_)
    if classes.dtype.kind not in 'USO' or set(classes.tolist())!={'A','B'}:
        raise ValueError('Expected string A/B model, never boolean C model')
    if observation is None:
        return dict(status='missing_parent_observation',grade=None,probabilities=None,policy=policy)
    if tuple(observation['facts'])!=FEATURES:raise ValueError('Expected named partial15 facts')
    present=observation['facts']['local_pullback_present']
    if present not in (0.,1.):raise ValueError('Expected binary observation mask')
    if policy=='complete15' and not present:
        return dict(status='local_pullback_unobserved',grade=None,probabilities=None,policy=policy)
    probabilities=head.predict_proba([list(observation['facts'].values())])[0]
    i=int(np.argmax(probabilities));grade=str(classes[i]) if probabilities[i]>=.65 else None
    return dict(status='measured',grade=grade,probabilities=[float(p) for p in probabilities],
                classes=classes.tolist(),policy=policy,confidence_backoff=.65)


def pick(evidence,old):
    return evidence['grade'] if old in ('A','B') and evidence['grade'] is not None else old


@contextmanager
def candidate_scope(AB_head,policy,C_head):
    old_features=joint.case_features;old_score=joint.score_entry
    def features(ds,at,side,keys):
        r=old_features(ds,at,side,keys);obs=observe(ds,at,side)
        r['LK_AB15_observation']=obs;r['LK_AB15_evidence']=evaluate(obs,AB_head,policy)
        r['LK_C_evidence']=evaluate_C(obs,C_head)
        return r
    def score(record,bundle,dl_override=None):
        raw=old_score(record,bundle,dl_override);grade=pick(record['LK_AB15_evidence'],raw['lk'])
        if should_veto({'lk':grade},record['LK_C_evidence']):grade='C'
        if grade==raw['lk']:return raw
        altered={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(grade)}}
        return old_score(record,altered,dl_override)
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield


def predict(snapshot,bundle,AB_head,policy):
    """bundle is the pinned recipe7; public input remains market-only."""
    calls=[]
    with candidate_scope(AB_head,policy,bundle.C_model):
        old=joint.case_features
        def measured(ds,at,side,keys):
            r=old(ds,at,side,keys)
            calls.append(dict(at=at,side=side,input_sha=r['sha'],
                              AB=r['LK_AB15_evidence'],C=r['LK_C_evidence']))
            return r
        with patch.object(joint,'case_features',measured):
            result=original_predict(snapshot,bundle.previous.previous)
    assert len(calls)==1 and (calls[0]['at'],calls[0]['side'],calls[0]['input_sha'])==(result['bar'],result['direction'],result['entry_sha'])
    return {**result,'lk_AB15_input_calls':calls,'research_variant':'LK_AB15_'+policy}
