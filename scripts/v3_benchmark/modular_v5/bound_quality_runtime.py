"""Swap PT grading module only; optionally isolate its prelaunch cutoff."""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .contracts import Context,digest
from .pt_bound_quality import assess,BoundProbabilities
from .pt_pool import prepare_expanded,auto_band
from .pt_retained_witness import review as original_review
from . import retained_trial_runtime as assembly
from . import research_runtime_v3 as parent
from . import research_runtime_v4 as current
from .wide_seed_runtime import context_scope as wide_context_scope
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry


def review(ds,at,side,grades,head,stop,quality_model,clip):
    if side!='long' or grades['pt'] not in ('A','B'):
        return original_review(ds,at,side,grades,head,stop,True,'candidate',0)
    ctx=Context.freeze(ds,at,side);main=runtime.select_structure(dict(dataset=ctx.dataset,sha256=digest(ctx.dataset)),side)['main']
    pair=prepare_expanded(ctx.dataset,f'{at}_{side}',parent=main,wick=True) if main else None
    if not pair:return original_review(ds,at,side,grades,head,stop,True,'candidate',0)
    opts,_=pair;order=np.argsort(head['selector'].predict([v['x'] for v in opts]));winner=opts[int(order[0])]
    end=min(main[1],at-1);prior=auto_band(ctx.dataset['bars'][main[0]:end+1]);half=(prior[1]-prior[0])/2
    band=[float(winner['center']-half),float(winner['center']+half)]
    launch=at-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])+1
    quality_end=min(end,launch-1) if clip else end
    if quality_end-main[0]<3:return original_review(ds,at,side,grades,head,stop,True,'candidate',0)
    quality_ctx=Context.freeze(ds,at,side,[main[0],quality_end],launch if clip else None)
    result=assess(quality_ctx,band,quality_model)
    if not clip:np.testing.assert_allclose(result.facts['vector'],winner['grade_features'],rtol=1e-12,atol=1e-12)
    probs=[result.facts['probabilities'][str(k)] for k in quality_model.classes_]
    bound=BoundProbabilities(quality_model.classes_,probs,winner['grade_features'])
    g,trace=original_review(ds,at,side,grades,{**head,'grader':bound},stop,True,'candidate',0)
    trace={**trace,'bound_quality':dict(algorithm=result.algorithm,context_key=result.context_key,band=band,
        full_price_window=[main[0],end],quality_window=[main[0],quality_end],launch=launch,clipped=clip,
        probabilities=result.facts['probabilities'],predicted=result.grade)}
    return g,trace


@contextmanager
def context_scope(bundle,wide=False):
    factory=wide_context_scope if wide else parent.context_scope
    with factory(bundle):yield


def predict(snapshot,bundle,quality_model,clip=False,wide=False):
    if bundle.variant!=current.VERSION:raise ValueError('Expected accepted V4 research bundle')
    def bound_review(ds,at,side,grades,head,stop,enabled=True,band_mode='candidate',close_tolerance=0):
        if not enabled or band_mode!='candidate' or close_tolerance!=0:raise ValueError('Frozen current PT policy only')
        return review(ds,at,side,grades,head,stop,quality_model,clip)
    with patch.object(assembly,'review',bound_review):
        if wide:
            with patch.object(parent,'context_scope',wide_context_scope):r=current.predict(snapshot,bundle)
        else:r=current.predict(snapshot,bundle)
    return {**r,'research_variant':'bound35_PT_quality_trial'+('_prelaunch' if clip else '')+('_wide' if wide else '')}
