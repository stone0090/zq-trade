"""Prior-only candidate ordering, separate from maturity and TY letters."""
from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import patch
import numpy as np
from .contracts import digest
from .ty import NAMES
from .ty_candidates import frame,observation
from .ty_classifier import TYHead,point as grade_point
from .research_runtime_v13 import predict as previous_predict
import v5_joint_replay as joint

class WindowRanker:
    def __init__(self,model):
        if model.n_features_in_!=11 or np.asarray(model.classes_).dtype.kind!='b' or set(model.classes_)!={False,True}:raise ValueError('Boolean coordinate ranker on11 named prior facts required, not a TY letter head')
        self.model=model
    def choose(self,f):
        scores=np.asarray(self.model.decision_function([[r['prior_facts'][k] for k in NAMES] for r in f['candidates']]),dtype=float)
        if scores.shape!=(len(f['candidates']),) or not np.isfinite(scores).all():raise ValueError('Finite per-candidate ranking required')
        return int(np.argmax(scores)),scores.tolist()

def select(f,ranker=None):
    if f is None:raise ValueError('Missing TY frame cannot be graded')
    index=f['legacy_index'] if ranker is None else ranker.choose(f)[0]
    return observation(f,index),dict(launch=f['launch'],selected_index=index,selected_span=f['candidates'][index]['span'],legacy_index=f['legacy_index'],legacy_span=f['candidates'][f['legacy_index']]['span'],role='coordinate_candidate_only_not_maturity_or_grade')

@contextmanager
def candidate_scope(ranker,receipts=None):
    receipts=receipts if receipts is not None else [];original=joint.measure
    def measured(bars,side):
        f=frame(bars,side)
        if f is None:return original(bars,side)
        observed,receipt=select(f,ranker);receipts.append(dict(market_key=digest(dict(bars=bars,side=side)),**receipt));return observed
    with patch.object(joint,'measure',measured):yield

def point(dataset,at,side,bundle,ranker,model=None):
    receipts=[];head=TYHead(bundle.TY_model if model is None else model,'prior11')
    with candidate_scope(ranker,receipts):r,f=grade_point(dataset,at,side,bundle.previous,head)
    assert len(receipts)==1
    return r,f,receipts[0]

def predict(snapshot,bundle,ranker,model=None):
    receipts=[];changed=bundle if model is None else replace(bundle,TY_model=model)
    with candidate_scope(ranker,receipts):r=previous_predict(snapshot,changed)
    assert receipts and all(c==receipts[0] for c in receipts), 'Expected one physical TY context; identical duplicate observations retain their call count'
    return {**r,'TY_window_rank':receipts[0],'TY_window_rank_observation_calls':len(receipts)}
