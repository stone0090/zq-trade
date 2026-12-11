"""Change the PT object cutoff, retaining the exact policy and all heads."""
from contextlib import contextmanager
from unittest.mock import patch
from .contracts import Context,digest
from .pt_object_scope import produce,MODES
from .pt_retained_witness import review as original_review,assess
from .research_runtime_v8 import predict as original_predict
from . import pt_retained_witness,entry_assessment,retained_trial_runtime


def review(ds,at,side,grades,head,stop_heads,mode,enabled=True,band_mode='candidate',close_tolerance=0):
    if mode not in MODES:raise ValueError('Unknown PT measurement mode')
    if side!='long' or grades['pt'] not in ('A','B'):
        return original_review(ds,at,side,grades,head,stop_heads,enabled,band_mode,close_tolerance)
    if not enabled or band_mode!='candidate' or close_tolerance!=0:raise ValueError('Frozen current PT policy required')
    context=Context.freeze(ds,at,side);obj=produce(context,head['selector'],mode);r=obj.result
    def pair(dataset,key,parent=None,wick=False):
        if key!=f'{at}_long' or digest(Context.freeze(dataset,at,'long').dataset)!=digest(context.dataset):raise ValueError('PT object belongs to a different assessment')
        if parent is not None and list(parent)!=list(r.spans.get('market_parent',())):raise ValueError('PT parent binding mismatch')
        return obj.pair
    def witness(dataset,clock,direction,provided_head,requested_band='candidate',tolerance=0):
        if requested_band!='candidate' or tolerance!=0 or (clock,direction)!=(at,'long'):raise ValueError('PT witness binding mismatch')
        if r.status!='measured':return None
        assert digest(Context.freeze(dataset,clock,direction).dataset)==digest(context.dataset)
        launch=r.facts['launch_hypothesis'];parent=[r.spans['market_parent'][0],min(r.spans['market_parent'][1],launch-1)]
        if parent[1]-parent[0]<6:return None
        return assess(Context.freeze(ds,at,side,parent,launch),r.facts['selected_center'],r.facts['selected_band'],0)
    with patch.object(pt_retained_witness,'prepare_expanded',pair),patch.object(pt_retained_witness,'evidence',witness):
        updated,trace=original_review(ds,at,side,grades,head,stop_heads,enabled,band_mode,close_tolerance)
    return updated,{**trace,'PT_object':dict(algorithm=r.algorithm,status=r.status,context_key=r.context_key,facts=r.facts,spans=r.spans)}


@contextmanager
def candidate_scope(mode):
    def selected(ds,at,side,grades,head,stop_heads,enabled=True,band_mode='candidate',close_tolerance=0):
        return review(ds,at,side,grades,head,stop_heads,mode,enabled,band_mode,close_tolerance)
    with patch.object(entry_assessment,'review',selected),patch.object(retained_trial_runtime,'review',selected):yield


def predict(snapshot,bundle,mode):
    with candidate_scope(mode):return original_predict(snapshot,bundle)
