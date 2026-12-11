"""Qualify LK measurement clipping with an observed, same-object price exit.

The old run locator and market parent stay fixed. Missing PT evidence preserves
the old measurement. An unconfirmed exit is not a certified absence of startup.
This research factor only proposes retaining the current parent through its
own end when there is no outside close, opening gap or already-outside boundary.
"""
from contextlib import contextmanager
from unittest.mock import patch
from .contracts import Context,ModuleResult
from . import lk_partial
from .pt_reaction_candidates import produce as produce_PT
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .research_runtime_v10 import predict as original_predict

MODES=('legacy','conditional')
ORIGINAL_CUTOFF=lk_partial.legacy_cutoff


def measure(context,price_object):
    if context.parent is not None or context.launch is not None:raise ValueError('Public departure evidence accepts no expected bounds')
    price_object.validate(context)
    if context.side!='long' or price_object.status!='measured':
        return ModuleResult('lk',context.key,'lk_same_PT_departure_evidence_v1','missing_evidence',dict(reason='same_selected_long_PT_object_unavailable'),{}).validate(context)
    f=price_object.facts;parent=price_object.spans['parent'];first=int(f['launch_hypothesis']);lower,upper=map(float,f['selected_band']);bars=context.dataset['bars']
    if not 1<=first<=context.at:raise ValueError('Closed run hypothesis with prior boundary required')
    eps=max(abs(upper),1)*1e-8;events=[]
    for i in range(first,context.at+1):
        b=bars[i];previous=bars[i-1]['Close']
        events.append(dict(bar=i,time=b['time'],Open=float(b['Open']),Close=float(b['Close']),close_beyond=bool(b['Close']>upper+eps),
            body_cross=bool(b['Open']<=upper+eps and b['Close']>upper+eps),gap_beyond=bool(b['Open']>upper+eps and previous<=upper+eps)))
    boundary=bool(bars[first-1]['Close']>upper+eps);outside=bool(boundary or any(r['close_beyond'] or r['gap_beyond'] for r in events))
    facts=dict(selected_PT_band=[lower,upper],selected_PT_center=float(f['selected_center']),heuristic_launch=first,events=events,
        boundary_previous_close_beyond=boundary,departure_evidence_observed=outside,
        state='departure_evidence_observed' if outside else 'departure_evidence_not_established',
        scope='Same-object geometric evidence only. An unconfirmed outer-edge exit does not prove no startup, no independent parent or any LK grade.')
    return ModuleResult('lk',context.key,'lk_same_PT_departure_evidence_v1','measured',facts,
        dict(market_parent=list(parent),hypothetical_run=[first,context.at],boundary=[first-1,first-1])).validate(context)


def produce(context,selector):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected parent/launch cannot enter public departure production')
    if len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:raise ValueError('Exactly closed market prefix required')
    with numeric_scope():obj=produce_PT(context,selector)
    return measure(context,obj)


def choose_context(context,evidence,mode):
    if mode not in MODES:raise ValueError('Frozen cutoff factor required')
    if context.launch is not None:raise ValueError('Input must be an assessed parent, not a supplied launch')
    blank=Context.freeze(context.dataset,context.at,context.side);evidence.validate(blank);old=ORIGINAL_CUTOFF(context);new=old;reason='frozen_legacy_cutoff'
    if evidence.status=='measured':
        if tuple(evidence.spans['market_parent'])!=context.parent:raise ValueError('PT object and LK market parent disagree')
        if evidence.facts['heuristic_launch']!=old.launch:raise ValueError('PT/LK run hypothesis mismatch')
        if mode=='conditional' and not evidence.facts['departure_evidence_observed'] and context.parent is not None:
            if old.parent is None or context.parent[1]>old.parent[1]:
                new=Context.freeze(context.dataset,context.at,context.side,context.parent,None);reason='retain_closed_parent_without_established_departure'
    elif mode=='conditional':reason='missing_PT_evidence_keep_legacy'
    trace=dict(mode=mode,assessment_key=blank.key,applied=new.parent!=old.parent,reason=reason,old_parent=old.parent,new_parent=new.parent,old_launch=old.launch,new_launch=new.launch,
        evidence=dict(algorithm=evidence.algorithm,status=evidence.status,context_key=evidence.context_key,facts=evidence.facts,spans=evidence.spans))
    return new,trace


@contextmanager
def candidate_scope(selector,mode,receipts=None,cache=None):
    if mode not in MODES:raise ValueError('Frozen cutoff factor required')
    receipts=receipts if receipts is not None else [];cache=cache if cache is not None else {}
    def selected(context):
        key=context.key,id(selector)
        if key not in cache:cache[key]=produce(Context.freeze(context.dataset,context.at,context.side),selector)
        new,trace=choose_context(context,cache[key],mode);receipts.append(trace);return new
    with patch.object(lk_partial,'legacy_cutoff',selected):yield


def predict(snapshot,bundle,mode):
    base=bundle.previous.previous.previous.previous.previous;receipts=[]
    with candidate_scope(base.pt['selector'],mode,receipts):result=original_predict(snapshot,bundle)
    assert len(receipts)==1
    return {**result,'LK_cutoff_decisions':receipts}
