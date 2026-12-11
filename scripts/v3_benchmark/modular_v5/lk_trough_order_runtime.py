"""Route one added order scalar only into AB; keep the original C observation."""
from contextlib import contextmanager
from dataclasses import asdict, replace
from unittest.mock import patch
import numpy as np
from .contracts import Context, ModuleResult, digest
from .lk_trough_order import measure, FEATURES
from .lk_partial import FEATURES as ORIGINAL
from . import lk_ab_partial_runtime as AB_runtime
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import predict as original_predict
from .ty_classifier import point as original_point, TYHead


class BoundOrderHead:
    def __init__(self, model, old, state):
        if model.n_features_in_ != 16 or not np.array_equal(model.classes_, old.classes_):
            raise ValueError('AB16 and unchanged original AB classes required')
        self.model, self.old, self.state = model, old, state

    @property
    def classes_(self):return self.old.classes_

    def predict_proba(self, X):
        if 'result' not in self.state:
            raise ValueError('Actual LK observation must be bound before AB grading')
        old = self.state['old_observation']
        if old is None:raise ValueError('Missing old observation is not a zero vector')
        if tuple(old['facts']) != ORIGINAL:raise ValueError('Original15 named schema required')
        values = np.asarray(X, dtype=float)
        np.testing.assert_array_equal(values, np.asarray([list(old['facts'].values())]))
        result = self.state['result']
        if result.context_key != self.state['context_key']:
            raise ValueError('Foreign order fact context')
        if result.status != 'measured':
            return self.old.predict_proba(values)
        obs = result.facts['observation']
        if tuple(obs['facts']) != FEATURES or result.facts['value'] is None:
            raise ValueError('Measured ordered16 schema required')
        return self.model.predict_proba([list(obs['facts'].values())])

    def predict(self, X):return np.asarray(self.classes_)[np.argmax(self.predict_proba(X), axis=1)]


def install(bundle, model, state):
    if model is None:return bundle
    b13=bundle.previous; b12=b13.previous
    b11,b10,b9,b8,b7,b5,b4=clock_layers(b12)
    n8=replace(b8,AB_model=BoundOrderHead(model,b8.AB_model,state))
    # The C15 bundle below b8 is exactly the original object.
    n9=replace(b9,previous=n8); n10=replace(b10,previous=n9)
    n12=replace(b12,previous=replace(b11,previous=n10))
    return replace(bundle,previous=replace(b13,previous=n12))


def cached_measurements(points, runtime):
    result={}
    for key,p in points.items():
        value=ModuleResult(**runtime[key])
        index=(p['input_sha'],p['side'],digest(p['lk_AB15_observation']))
        if index in result:assert asdict(result[index])==asdict(value)
        result[index]=value
    return result


@contextmanager
def candidate_scope(state, receipts, cache=None):
    original=AB_runtime.observe
    def observed(ds,at,side):
        old=original(ds,at,side); ctx=Context.freeze(ds,at,side)
        index=(digest(ctx.dataset),side,digest(old))
        result=cache.get(index) if cache is not None else None
        cached=result is not None
        if result is None:result=measure(ctx,old)
        result.validate(ctx)
        state.update(result=result,old_observation=old,context_key=ctx.key)
        receipts.append(dict(result=asdict(result),completed_fact_reused=cached))
        return old  # C15 and compatibility hooks see unchanged original15 only.
    with patch.object(AB_runtime,'observe',observed):yield


def point(dataset,at,side,bundle,model=None,cache=None):
    state={};receipts=[];changed=install(bundle,model,state)
    with candidate_scope(state,receipts,cache):
        r,f=original_point(dataset,at,side,changed.previous.previous,TYHead(changed.TY_model,'prior11'))
    assert len(receipts)==1
    r.update(lk_AB15_observation=f['LK_AB15_observation'],lk_AB15_evidence=f['LK_AB15_evidence'],
             lk_C_evidence=f['LK_C_evidence'],lk_order_measurement=receipts[0]['result'])
    return r,f,receipts


def predict(snapshot,bundle,model=None,cache=None):
    state={};receipts=[];changed=install(bundle,model,state)
    with candidate_scope(state,receipts,cache):result=original_predict(snapshot,changed)
    assert len(receipts)==1
    return {**result,'source_research_variant':result.get('research_variant'),
            'research_variant':'modular-lk-trough-order-AB16-C15',
            'lk_order_measurement':receipts[0]['result'],
            'lk_order_fact_reused':receipts[0]['completed_fact_reused']}
