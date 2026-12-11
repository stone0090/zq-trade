"""Bind one added LK scalar to the exact original15 observation in recipe14."""
from contextlib import contextmanager
from dataclasses import replace,asdict
from unittest.mock import patch
import numpy as np
from .contracts import Context
from .lk_head_center_shift import measure,FEATURES
from . import lk_ab_partial_runtime as AB_runtime
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import predict as original_predict
from .ty_classifier import point as original_point,TYHead


class Bound16Head:
    def __init__(self,model,old,state):
        if model.n_features_in_!=16 or not np.array_equal(model.classes_,old.classes_):raise ValueError('Matched16-column model and unchanged target classes required')
        self.model,self.old,self.state=model,old,state
    @property
    def classes_(self):return self.old.classes_
    def predict_proba(self,X):
        if 'result' not in self.state:raise ValueError('Actual current LK observation must be measured first')
        result=self.state['result'];old=self.state['old_observation']
        if old is None:raise ValueError('Missing observation is not a zero model input')
        values=np.asarray(X,dtype=float);np.testing.assert_array_equal(values,np.asarray([list(old['facts'].values())]))
        if result.status!='measured':return self.old.predict_proba(values)
        if result.context_key!=self.state['context_key']:raise ValueError('Foreign added feature context')
        obs=result.facts['observation']
        if tuple(obs['facts'])!=FEATURES:raise ValueError('Named16 feature schema required')
        return self.model.predict_proba([list(obs['facts'].values())])
    def predict(self,X):return np.asarray(self.classes_)[np.argmax(self.predict_proba(X),axis=1)]


def install(bundle,AB_model,C_model,state):
    b13=bundle.previous;b12=b13.previous;b11,b10,b9,b8,b7,b5,b4=clock_layers(b12)
    AB=b8.AB_model if AB_model is None else Bound16Head(AB_model,b8.AB_model,state)
    C=b7.C_model if C_model is None else Bound16Head(C_model,b7.C_model,state)
    n7=replace(b7,C_model=C);n8=replace(b8,AB_model=AB,previous=n7);n9=replace(b9,previous=n8);n10=replace(b10,previous=n9);n12=replace(b12,previous=replace(b11,previous=n10))
    return replace(bundle,previous=replace(b13,previous=n12))


@contextmanager
def candidate_scope(state,receipts):
    original=AB_runtime.observe
    def observed(ds,at,side):
        old=original(ds,at,side);ctx=Context.freeze(ds,at,side);result=measure(ctx,old)
        state.update(result=result,old_observation=old,context_key=ctx.key)
        receipts.append(asdict(result));return old
    with patch.object(AB_runtime,'observe',observed):yield


def point(dataset,at,side,bundle,AB_model=None,C_model=None):
    state={};receipts=[];changed=install(bundle,AB_model,C_model,state)
    with candidate_scope(state,receipts):r,f=original_point(dataset,at,side,changed.previous.previous,TYHead(changed.TY_model,'prior11'))
    assert len(receipts)==1
    r.update(lk_AB15_observation=f['LK_AB15_observation'],lk_AB15_evidence=f['LK_AB15_evidence'],lk_C_evidence=f['LK_C_evidence'],lk_center_shift_measurement=receipts[0])
    return r,f


def predict(snapshot,bundle,AB_model=None,C_model=None):
    state={};receipts=[];changed=install(bundle,AB_model,C_model,state)
    with candidate_scope(state,receipts):result=original_predict(snapshot,changed)
    assert len(receipts)==1
    return {**result,'LK_center_shift_measurement':receipts[0]}
