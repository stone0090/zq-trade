"""Transfer the exact frozen PT policy to signed short measurements.

Only its input coordinates change. Preserve the real short parent, all fitted
heads, old A/B eligibility, confidence policy, witnesses and downstream stops.
Use in a serialized research worker; all temporary bindings are restored.
"""
from contextlib import contextmanager
from unittest.mock import patch
from .contracts import Context,digest
from .pt import normalize
from .pt_signed_input import SignedPTInputProducer
from .pt_retained_witness import review as original_review
from .research_runtime_v8 import predict as original_predict
from . import pt_pool,entry_assessment,retained_trial_runtime
from core import teacher_v3_runtime as runtime
import v5_upper_edge_witness as upper


def physical_trace(value,context):
    if isinstance(value,list):return [physical_trace(v,context) for v in value]
    if not isinstance(value,dict):return value
    result={k:physical_trace(v,context) for k,v in value.items()}
    if 'band' in value:result['band']=[-value['band'][1],-value['band'][0]]
    for key in ('center','previous_close','opened','closest_close'):
        if key in value:result[key]=-value[key]
    if 'context_key' in value and 'parent' in value and 'launch' in value:
        result['signed_context_key']=value['context_key']
        result['context_key']=Context.freeze(context.dataset,context.at,'short',value['parent'],value['launch']).key
    return result


@contextmanager
def canonical_parent_scope(signed,structure):
    sha=digest(signed);old_pool=pt_pool.analyze;old_upper=upper.analyze;old_select=runtime.select_structure
    def analyze(original):
        def call(snapshot,side):
            if side=='long' and snapshot['sha256']==sha:
                if digest(snapshot['dataset'])!=sha:raise ValueError('Signed context hash mismatch')
                return {'structure':structure}
            return original(snapshot,side)
        return call
    def selected(snapshot,side):
        if side=='long' and snapshot['sha256']==sha:
            if digest(snapshot['dataset'])!=sha:raise ValueError('Signed context hash mismatch')
            return structure
        return old_select(snapshot,side)
    with patch.object(pt_pool,'analyze',analyze(old_pool)),patch.object(upper,'analyze',analyze(old_upper)),patch.object(runtime,'select_structure',selected):yield


def review(ds,at,side,grades,head,stop_heads,producer,enabled=True,band_mode='candidate',close_tolerance=0):
    if side!='short':return original_review(ds,at,side,grades,head,stop_heads,enabled,band_mode,close_tolerance)
    if grades['pt'] not in ('A','B'):return grades,{}
    context=Context.freeze(ds,at,side);observed=producer.produce(context,head['selector'])
    if observed.status!='measured':return grades,dict(status=observed.status,reason=observed.facts.get('reason'))
    signed={**context.dataset,'bars':normalize(context.dataset['bars'],'short')};structure=producer._base[context.key]
    with canonical_parent_scope(signed,structure):
        updated,trace=original_review(signed,at,'long',grades,head,stop_heads,enabled,band_mode,close_tolerance)
    expected=float(head['grader'].predict_proba([observed.facts['vector']])[0,list(head['grader'].classes_).index('B')])
    if 'prob' in trace:assert abs(trace['prob']-expected)<1e-10
    return updated,{**physical_trace(trace,context),
                    'normalization':dict(original_input_sha=digest(context.dataset),signed_measurement_sha=digest(signed),
                                         parent_hypothesis=structure['main'],selected_band=observed.facts['selected_band'],
                                         selected_coords=observed.facts['selected_coords'],scope='Signed short input only; original market parent and frozen policy retained')}


@contextmanager
def candidate_scope(producer=None):
    producer=producer or SignedPTInputProducer()
    def measured(ds,at,side,grades,head,stop_heads,enabled=True,band_mode='range',close_tolerance=0):
        return review(ds,at,side,grades,head,stop_heads,producer,enabled,band_mode,close_tolerance)
    with patch.object(entry_assessment,'review',measured),patch.object(retained_trial_runtime,'review',measured):yield


def predict(snapshot,bundle):
    with candidate_scope():return original_predict(snapshot,bundle)
