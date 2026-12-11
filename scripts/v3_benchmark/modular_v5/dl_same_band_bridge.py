"""A selected numerical PT object has completed reactions across a90-bar boundary.

This is evidence against an additional empirical DL veto, not an accumulation
start detector. Equal prices across time do not prove structural continuity.
Opening above the band and closing back are exposed separately from retained
opening bodies; neither event is silently relabeled as the other.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .contracts import Context,ModuleResult
from . import dl_preserved_veto
from .pt_reaction_candidates import produce as produce_PT
from .pt_reaction_numeric import candidate_scope as numeric_scope
import v5_joint_replay as joint

POLICIES=('close_bridge','body_bridge')
EPS=1e-9
ORIGINAL_HEAD=dl_preserved_veto.RetainedCHead


def measure(context,price_object):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds cannot enter bridge facts')
    price_object.validate(context)
    if price_object.status!='measured':return ModuleResult('dl',context.key,'dl_same_numeric_band_bridge_v1','missing_evidence',dict(reason='missing_selected_market_price_object'),{}).validate(context)
    f=price_object.facts;launch=int(f['launch_hypothesis']);end=launch-1;boundary=end-89
    if not 0<=end<context.at or launch>context.at:raise ValueError('Closed prelaunch object required')
    if boundary<1:return ModuleResult('dl',context.key,'dl_same_numeric_band_bridge_v1','missing_evidence',dict(reason='insufficient_closed_history_for90_boundary'),dict(search=[0,end])).validate(context)
    sign=1 if context.side=='long' else -1;unit=float(f['unit']);center=sign*float(f['selected_center'])
    if not np.isfinite(unit) or unit<=0:raise ValueError('Positive market unit required')
    band=sorted(sign*float(p) for p in f['selected_band']);lower,upper=np.round((np.asarray(band)-center)/unit,9)
    rows=context.dataset['bars'][:end+1];keys=('Open','High','Low','Close') if sign==1 else ('Open','Low','High','Close');o,h,l,c=np.round((sign*np.asarray([[b[k] for b in rows] for k in keys])-center)/unit,9)
    touched=np.flatnonzero((h>=lower-EPS)&(l<=upper+EPS));groups=[]
    for value in touched:
        i=int(value)
        if not groups or np.any(h[groups[-1][-1]+1:i]<lower-.5-EPS):groups.append([])
        groups[-1].append(i)
    events=[]
    for j,group in enumerate(groups):
        peak=max(group,key=lambda i:h[i]);stop=groups[j+1][0] if j+1<len(groups) else len(rows);away=np.flatnonzero(h[group[-1]+1:stop]<lower-.5-EPS)
        if not len(away):continue
        first=group[-1]+1+int(away[0]);depth=float(-np.min(l[first:stop]));approached=bool(peak>0 and c[peak-1]<=upper+EPS);retained_close=bool(c[peak]<=upper+EPS);retained_open=bool(o[peak]<=upper+EPS);accepted=bool(approached and retained_close and depth>=2-EPS)
        events.append(dict(peak=peak,time=rows[peak]['time'],group=[group[0],group[-1]],away=first,depth_units=depth,approached_from_inside=approached,retained_close=retained_close,retained_open=retained_open,close_qualified=accepted,body_qualified=bool(accepted and retained_open),before_boundary=bool(peak<boundary),outside_selected_parent=bool(peak<price_object.spans['parent'][0])))
    results={}
    for policy,field in [('close_bridge','close_qualified'),('body_bridge','body_qualified')]:
        selected=[r['peak'] for r in events if r[field]];old=[i for i in selected if i<boundary];new=[i for i in selected if i>=boundary]
        results[policy]=dict(qualified_pivots=selected,old_pivots=old,current_pivots=new,supports_bridge=bool(len(selected)>=3 and old and new),state='numerical_band_bridge' if len(selected)>=3 and old and new else ('no_earlier_qualified_reaction' if not old else ('no_current_qualified_reaction' if not new else 'fewer_than3_qualified_reactions')))
    facts=dict(selected_center=float(f['selected_center']),selected_band=list(f['selected_band']),unit=unit,launch_hypothesis=launch,boundary90=boundary,events=events,policies=results,independent_accumulation='not_certified',scope='Same numerical market price object and completed reactions only. This can protect an old empirical S from an extra veto; it never assigns S, proves an onset or resets an old C. Full prior prefix searched, so distant regimes remain a possible ambiguity.')
    return ModuleResult('dl',context.key,'dl_same_numeric_band_bridge_v1','measured',facts,dict(search=[0,end],prospective90=[boundary,end],selected_PT_parent=price_object.spans['parent'])).validate(context)


def produce(context,selector):
    if len(context.dataset['bars'])!=context.at+1:raise ValueError('Exactly closed prefix required')
    with numeric_scope():obj=produce_PT(context,selector)
    return measure(context,obj)


class BridgeHead(ORIGINAL_HEAD):
    def __init__(self,old,new,state,policy):super().__init__(old,new);self.state=state;self.policy=policy
    def protected(self):
        if 'result' not in self.state:raise ValueError('DL bridge needs the actual measured entry context')
        r=self.state['result'];return r.status=='measured' and r.facts['policies'][self.policy]['supports_bridge']
    def predict(self,X):return self.old.predict(X) if self.protected() else super().predict(X)
    def predict_proba(self,X):return self.old.predict_proba(X) if self.protected() else super().predict_proba(X)


@contextmanager
def candidate_scope(selector,policy,receipts=None):
    if policy not in POLICIES:raise ValueError('Frozen bridge policy required')
    state={};receipts=receipts if receipts is not None else [];original=joint.case_features
    def features(ds,at,side,keys):
        f=original(ds,at,side,keys);ctx=Context.freeze(ds,at,side);result=produce(ctx,selector);state['result']=result;receipts.append(dict(input_sha=f['sha'],context_key=ctx.key,status=result.status,facts=result.facts,spans=result.spans));return f
    def head(old,new):return BridgeHead(old,new,state,policy)
    with patch.object(joint,'case_features',features),patch.object(dl_preserved_veto,'RetainedCHead',head):yield


def predict(snapshot,bundle,policy):
    from .research_runtime_v11 import predict as prior_predict
    base=bundle.previous.previous.previous.previous.previous.previous;receipts=[]
    with candidate_scope(base.pt['selector'],policy,receipts):result=prior_predict(snapshot,bundle)
    assert len(receipts)==1 and receipts[0]['input_sha']==result['entry_sha']
    return {**result,'DL_band_bridge':receipts[0],'DL_band_bridge_policy':policy}
