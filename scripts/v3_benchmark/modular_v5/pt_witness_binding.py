"""A witness at a disjoint price band cannot protect the selected PT object.

Overlap is only a necessary object-consistency check. It is not a new PT grade
or a certificate that the original geometric peaks are independent reactions.
"""
import math
from contextlib import contextmanager,nullcontext
from unittest.mock import patch
from .contracts import Context,ModuleResult,digest
from . import pt_policy,pt_retained_witness,entry_assessment,retained_trial_runtime
from .pt_reaction_candidates import prepare as reaction_prepare
from .pt_pool import prepare_expanded
from .pt_reaction_candidates_runtime import candidate_scope as reaction_scope
from .parent_pt_reactions import winner
from .research_runtime_v8 import predict as original_predict
from core import teacher_v3_runtime as runtime
from v5_band_diagnostic import auto_band


def assess(context,selected_band,proof):
    if len(selected_band)!=2 or not all(math.isfinite(x) for x in selected_band) or selected_band[0]>selected_band[1]:raise ValueError('Finite ordered selected band required')
    if proof is None:
        return ModuleResult('pt',context.key,'pt_witness_object_binding_v1','missing_evidence',dict(selected_band=list(selected_band),reason='no_legacy_witness'),{}).validate(context)
    band=proof['band'];parent=proof['parent'];launch=proof['launch']
    if len(band)!=2 or not all(math.isfinite(x) for x in band) or band[0]>band[1]:raise ValueError('Finite ordered witness band required')
    if not 0<=parent[0]<=parent[1]<launch<=context.at or any(not parent[0]<=i<=parent[1] for i in proof['pivots']):raise ValueError('Witness outside closed prelaunch scope')
    overlap=bool(max(selected_band[0],band[0])<=min(selected_band[1],band[1]))
    return ModuleResult('pt',context.key,'pt_witness_object_binding_v1','measured',dict(selected_band=list(selected_band),witness_band=list(band),overlap=overlap,
        allow_legacy_protection=overlap,scope='Reject disjoint objects only; overlap does not certify PT grade or semantic independence.'),dict(witness_parent=list(parent),witness_pivots=list(proof['pivots']),launch=[launch,launch])).validate(context)


def review(ds,at,side,grades,head,stop_heads,pool,enabled=True,band_mode='candidate',close_tolerance=0):
    if pool not in ('old','reaction'):raise ValueError('Frozen pool factor required')
    if side!='long' or grades['pt'] not in ('A','B'):
        return pt_retained_witness.review(ds,at,side,grades,head,stop_heads,enabled,band_mode,close_tolerance)
    if not enabled or band_mode!='candidate' or close_tolerance!=0:raise ValueError('Accepted current policy required')
    context=Context.freeze(ds,at,side);main=runtime.select_structure(dict(dataset=context.dataset,sha256=digest(context.dataset)),side)['main']
    fn=reaction_prepare if pool=='reaction' else prepare_expanded;pair=fn(context.dataset,f'{at}_{side}',parent=main,wick=True)
    if not pair:
        return pt_retained_witness.review(ds,at,side,grades,head,stop_heads,enabled,band_mode,close_tolerance)
    center,_=winner(pair,head['selector']);end=min(main[1],at-1);prior=auto_band(context.dataset['bars'][main[0]:end+1]);half=(prior[1]-prior[0])/2;selected=[center-half,center+half]
    original_witness=pt_policy.verified_reactions;bindings=[]
    def bound_witness(dataset,key):
        if key!=f'{at}_{side}' or digest(Context.freeze(dataset,at,side).dataset)!=digest(context.dataset):raise ValueError('Witness called for another PT context')
        proof=original_witness(dataset,key);result=assess(context,selected,proof);bindings.append(dict(algorithm=result.algorithm,status=result.status,context_key=result.context_key,facts=result.facts,spans=result.spans,original_witness=proof))
        return proof if result.status=='measured' and result.facts['allow_legacy_protection'] else None
    scope=reaction_scope() if pool=='reaction' else nullcontext()
    with scope,patch.object(pt_policy,'verified_reactions',bound_witness):
        updated,trace=pt_retained_witness.review(ds,at,side,grades,head,stop_heads,enabled,band_mode,close_tolerance)
    return updated,{**trace,'PT_object_binding':dict(pool=pool,selected_band=selected,checks=bindings)}


@contextmanager
def candidate_scope(pool):
    def selected(ds,at,side,grades,head,stop_heads,enabled=True,band_mode='candidate',close_tolerance=0):
        return review(ds,at,side,grades,head,stop_heads,pool,enabled,band_mode,close_tolerance)
    with patch.object(entry_assessment,'review',selected),patch.object(retained_trial_runtime,'review',selected):yield


def predict(snapshot,bundle,pool):
    with candidate_scope(pool):return original_predict(snapshot,bundle)
