"""Partial15 LK facts plus seven measurements at the actual PT market object.

No GT parent or shoulder is accepted by the producer. The caller owns the
accepted market-context scope. Parent, launch clipping and old15 facts stay
fixed; missing price context explicitly retains the old15 model at inference.
"""
from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import patch
import numpy as np
from .contracts import Context,ModuleResult
from .lk_partial import FEATURES as OLD
from .lk_price_binding import FIELDS as EXTRA
from . import lk_ab_partial_runtime as AB_runtime
from .pt_reaction_candidates import produce as produce_PT
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .clock_cohort_coverage import clock_layers
from .research_runtime_v12 import predict as previous_predict

FEATURES=(*OLD,*EXTRA)
EPS=1e-9


def measure(context,observation,price_object):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds cannot enter market LK price facts')
    price_object.validate(context)
    if observation is None:return ModuleResult('lk',context.key,'lk_market_price22_v1','missing_evidence',dict(reason='missing_LK_market_observation',observation=None),{}).validate(context)
    if tuple(observation['facts'])!=OLD:raise ValueError('Named partial15 LK measurements required')
    start,end=observation['span']
    if not 0<=start<=end<=context.at:raise ValueError('LK body outside closed prefix')
    spans=dict(body=[start,end]);extra=dict.fromkeys(EXTRA,0.);price=None
    if price_object.status=='measured':
        parent=price_object.spans['parent']
        if start!=parent[0] or end>parent[1]:raise ValueError('LK and PT must share the same market parent hypothesis')
        f=price_object.facts;band=list(map(float,f['selected_band']));sign=1 if context.side=='long' else -1;center=sign*float(f['selected_center']);rows=context.dataset['bars'][start:end+1];unit=max(float(np.median([r['High']-r['Low'] for r in rows[-64:]])),1e-8)
        body=np.round((sign*np.asarray([(r['Open']+r['Close'])/2 for r in rows])-center)/unit,9);lower,upper=np.round((np.asarray(sorted(sign*p for p in band))-center)/unit,9);extra['pt_context_present']=1.
        for length in [8,32]:
            tail=body[-length:];q=np.quantile(tail,[.2,.5,.8]);name='tail'+str(length);extra[name+'_distance']=float(lower-q[1]);extra[name+'_near_fraction']=float(np.mean((tail>=lower-1-EPS)&(tail<=upper+EPS)));extra[name+'_body_spread']=float(q[2]-q[0])
        price=dict(selected_center=float(f['selected_center']),selected_band=band,price_unit=float(f['unit']),body_unit=unit,selected_parent=list(parent),price_window=price_object.spans['price_window'],reaction_window=price_object.spans['reaction_window'],launch_hypothesis=f['launch_hypothesis'],source_algorithm=price_object.algorithm)
        spans.update(price_parent=list(parent),price_window=price_object.spans['price_window'],reaction_window=price_object.spans['reaction_window'])
    extra={k:extra[k] for k in EXTRA};bound={**observation,'facts':{**observation['facts'],**extra},'price_status':'actual_market_object' if price is not None else 'missing_market_price_context','price_context':price,'unobserved_price_fields':[] if price is not None else list(EXTRA[1:])};assert tuple(bound['facts'])==FEATURES
    facts=dict(observation=bound,price_available=price is not None,price_context=price,scope='Last8/32 body distributions at the actual selected market object, not certified shoulders. Price selection may include bars after the inherited run onset; body span retains the old clipped measurement. Availability0 slots are placeholders and never used by the new model.')
    return ModuleResult('lk',context.key,'lk_market_price22_v1','measured',facts,spans).validate(context)


def produce_from_observed(context,observation,selector):
    if context.parent is not None or context.launch is not None or len(context.dataset['bars'])!=context.at+1:raise ValueError('Blank closed market context required')
    if observation is None:obj=ModuleResult('pt',context.key,'not_required','missing_evidence',{},{}).validate(context)
    else:
        with numeric_scope():obj=produce_PT(context,selector)
    return measure(context,observation,obj)


class BoundHead:
    def __init__(self,model,old,state):
        if model.n_features_in_!=22 or not np.array_equal(model.classes_,old.classes_):raise ValueError('Matched22-column model and old target classes required')
        self.model,self.old,self.state=model,old,state
    @property
    def classes_(self):return self.old.classes_
    def predict_proba(self,X):
        if 'result' not in self.state:raise ValueError('Actual LK price context must be measured first')
        r=self.state['result'];observed=self.state['old_observation']
        if observed is None:raise ValueError('Missing LK observation cannot be a model vector')
        values=np.asarray(X,dtype=float);expected=np.asarray([list(observed['facts'].values())]);np.testing.assert_array_equal(values,expected)
        if not r.facts.get('price_available'):return self.old.predict_proba(values)
        return self.model.predict_proba([list(r.facts['observation']['facts'].values())])
    def predict(self,X):return np.asarray(self.classes_)[np.argmax(self.predict_proba(X),axis=1)]


def install_models(bundle,AB_model,C_model,state):
    b11,b10,b9,b8,b7,b5,b4=clock_layers(bundle);AB=b8.AB_model if AB_model is None else BoundHead(AB_model,b8.AB_model,state);C=b7.C_model if C_model is None else BoundHead(C_model,b7.C_model,state);n7=replace(b7,C_model=C);n8=replace(b8,AB_model=AB,previous=n7);n9=replace(b9,previous=n8);n10=replace(b10,previous=n9)
    return replace(bundle,previous=replace(b11,previous=n10))


@contextmanager
def candidate_scope(selector,state,receipts=None):
    receipts=receipts if receipts is not None else [];original=AB_runtime.observe
    def observed(ds,at,side):
        old=original(ds,at,side);context=Context.freeze(ds,at,side);result=produce_from_observed(context,old,selector);state.update(result=result,old_observation=old);receipts.append(dict(context_key=context.key,status=result.status,facts=result.facts,spans=result.spans));return old
    with patch.object(AB_runtime,'observe',observed):yield


def predict(snapshot,bundle,AB_model=None,C_model=None):
    state={};receipts=[];selector=clock_layers(bundle)[-1].pt['selector'];modified=install_models(bundle,AB_model,C_model,state)
    with candidate_scope(selector,state,receipts):result=previous_predict(snapshot,modified)
    assert len(receipts)==1
    return {**result,'LK_market_price22':receipts[0]}
