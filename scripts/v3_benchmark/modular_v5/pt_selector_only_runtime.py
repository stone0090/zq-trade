"""Change the selector only inside PT review, preserving shared parent/DL/LK.

The original bundle is never rebuilt with a new selector. Thus the context
factory and DL numerical bridge keep the old selector. All PT witnesses inside
the actual review receive the same proposed selector, before stop decisions.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .contracts import Context,digest
from . import pt_witness_binding as binding,entry_assessment,pt_policy
from .research_runtime_v3 import context_scope
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .pt_retained_body import candidate_scope as body_scope
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import predict as original_predict
from .ty_classifier import point as original_point,TYHead
from .pt_reaction_candidates import prepare
from .pt_pool import auto_band
from core import teacher_v3_runtime as runtime


def selection_evidence(pair,old_selector,new_selector):
    """Change the price winner; hold the old grader's score-margin input fixed.

The existing grader learned a distance-regressor margin. A probability margin
would silently change that feature's units as well as the selected object.
"""
    options,unit=pair;X=[o['x'] for o in options];old=np.asarray(old_selector.predict(X));new=np.asarray(new_selector.predict(X));winner=options[int(np.argsort(new)[0])];order=np.argsort(old);margin=float(old[order[1]]-old[order[0]]) if len(order)>1 else 0.
    return [*winner['grade_features'],*winner['x'][:8],len(options),margin]


def measured_object(ds,at,side,head):
    context=Context.freeze(ds,at,side);main=runtime.select_structure(dict(dataset=context.dataset,sha256=digest(context.dataset)),side)['main']
    if main is None:return None
    with numeric_scope():pair=prepare(context.dataset,f'{at}_{side}',parent=main,wick=True)
    if not pair:return None
    options,unit=pair;costs=head['selector'].predict([o['x'] for o in options]);i=int(np.argsort(costs)[0]);chosen=options[i];end=min(main[1],at-1);prior=auto_band(context.dataset['bars'][main[0]:end+1]);half=(prior[1]-prior[0])/2;c=float(chosen['center'])
    return dict(parent=list(main),selected_center=c,selected_band=[c-half,c+half],selected_coords=list(map(int,chosen['coords'])),unit=float(unit),options=len(options),winner=i,selected_cost=float(costs[i]))


@contextmanager
def selector_scope(selector,receipts):
    original=binding.review
    def review(ds,at,side,grades,head,stop_heads,pool,enabled=True,band_mode='candidate',close_tolerance=0):
        use=selector is not None and side=='long' and grades['pt'] in ('A','B')
        proposed={**head,'selector':selector} if use else head
        evidence=pt_policy.evidence
        def selected_evidence(pair,rank):
            return selection_evidence(pair,head['selector'],selector) if use and rank is selector else evidence(pair,rank)
        with patch.object(pt_policy,'evidence',selected_evidence):
            result,trace=original(ds,at,side,grades,proposed,stop_heads,pool,enabled,band_mode,close_tolerance)
        obj=measured_object(ds,at,side,proposed) if side=='long' and grades['pt'] in ('A','B') else None
        if obj is not None and 'PT_object_binding' in trace:np.testing.assert_allclose(obj['selected_band'],trace['PT_object_binding']['selected_band'],rtol=1e-12,atol=1e-12)
        receipts.append(dict(input_sha=digest(Context.freeze(ds,at,side).dataset),at=at,side=side,selector_replaced=use,old_PT=grades['pt'],new_PT=result['pt'],PT_review_object=obj,grader_margin_policy='unchanged original-distance-selector margin'))
        return result,trace
    with patch.object(binding,'review',review):yield


def policy(context,bundle,machine_point,selector):
    """Actual PT policy; restored SF value encodes eligibility only, not a stage.

Reused old trace proves earlier release eligibility when that old PT downgrade
stopped downstream stages. Only this membership predicate matters to PT review.
Full changed assessments below recompute all stages with their actual values.
"""
    b4=clock_layers(bundle.previous.previous)[-1];g={**machine_point['grades'],'pt':machine_point['raw_heads']['pt']};restored='gap' in machine_point['pt_review'] and g['sf'] not in ('1st','2nd')
    if restored:g['sf']='1st'
    calls=[]
    with selector_scope(selector,calls),context_scope(b4),numeric_scope(),body_scope(),binding.candidate_scope('reaction'):
        grades,trace=entry_assessment.review(context.dataset,context.at,context.side,g,b4.pt,b4.stop,enabled=True,band_mode='candidate',close_tolerance=0)
    assert len(calls)==1
    return dict(final_PT=grades['pt'],trace=trace,call=calls[0],restored_prior_release_eligibility=restored,scope='Final_PT/policy trace only; synthetic SF membership is not a stage prediction.')


def point(dataset,at,side,bundle,selector=None):
    calls=[]
    with selector_scope(selector,calls):r,f=original_point(dataset,at,side,bundle.previous.previous,TYHead(bundle.TY_model,'prior11'))
    assert len(calls)==1 and calls[0]['input_sha']==r['input_sha']
    r.update(lk_AB15_observation=f['LK_AB15_observation'],lk_AB15_evidence=f['LK_AB15_evidence'],lk_C_evidence=f['LK_C_evidence'],PT_selector_only_calls=calls)
    return r,f


def predict(snapshot,bundle,selector=None):
    calls=[]
    with selector_scope(selector,calls):result=original_predict(snapshot,bundle)
    assert len(calls)==1 and calls[0]['input_sha']==result['entry_sha']
    return {**result,'PT_selector_only_calls':calls}
