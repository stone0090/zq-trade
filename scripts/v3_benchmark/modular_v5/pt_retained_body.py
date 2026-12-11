"""Separate a completed touch from a body that opened beyond the PT band.

Only the additional retained-close protection is qualified here. This does not
assign a PT grade, change the old classifier, or certify reaction independence.
"""
from contextlib import contextmanager
from unittest.mock import patch
from .contracts import ModuleResult
from . import pt_retained_witness
from .pt_witness_binding import review as bound_review,predict as bound_predict

ORIGINAL_ASSESS=pt_retained_witness.assess


def measure(context,proof):
    if proof is None:return ModuleResult('pt',context.key,'pt_retained_body_v1','missing_evidence',dict(reason='no_selected_object_proof'),{}).validate(context)
    parent=proof['parent'];launch=proof['launch'];upper=float(proof['band'][1]);eps=max(abs(upper),1)*1e-8;events=[]
    if not 0<=parent[0]<=parent[1]<launch<=context.at:raise ValueError('Proof outside closed prelaunch scope')
    for event in proof['events']:
        peak=event['peak']
        if not parent[0]<=peak<=parent[1]:raise ValueError('Event outside witness parent')
        bar=context.dataset['bars'][peak];opening_retained=bool(bar['Open']<=upper+eps)
        events.append(dict(peak=peak,opening_retained=opening_retained,Open=float(bar['Open']),Close=float(bar['Close']),old_accepted=bool(event['accepted']),qualified=bool(event['accepted'] and opening_retained)))
    kept=[r['peak'] for r in events if r['qualified']]
    return ModuleResult('pt',context.key,'pt_retained_body_v1','measured',dict(band=list(proof['band']),events=events,qualified_pivots=kept,
        qualifies_for_old_protection=len(kept)>=3,scope='Additional retained-close protection also needs the touch bar open below its upper edge. No new PT letter or independence assertion.'),dict(parent=list(parent),launch=[launch,launch])).validate(context)


def assess(context,center,band=None,close_tolerance=0):
    proof=ORIGINAL_ASSESS(context,center,band,close_tolerance)
    if proof is None:return None
    result=measure(context,proof)
    if not result.facts['qualifies_for_old_protection']:return None
    kept=result.facts['qualified_pivots']
    return {**proof,'algorithm':proof['algorithm']+'+body_open_retained_v1','pivots':kept,
        'events':[r for r in proof['events'] if r['peak'] in kept],
        'opening_body_qualification':dict(context_key=result.context_key,facts=result.facts,spans=result.spans)}


@contextmanager
def candidate_scope():
    with patch.object(pt_retained_witness,'assess',assess):yield


def review(ds,at,side,grades,head,stop_heads,pool='reaction',enabled=True,band_mode='candidate',close_tolerance=0):
    with candidate_scope():return bound_review(ds,at,side,grades,head,stop_heads,pool,enabled,band_mode,close_tolerance)


def predict(snapshot,bundle,pool='reaction'):
    with candidate_scope():return bound_predict(snapshot,bundle,pool)
