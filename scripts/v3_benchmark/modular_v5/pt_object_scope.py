"""Bind one market PT object to an explicit measurement cutoff.

The accepted caller still owns the common market parent. Public produce()
rejects supplied bounds. The fixed launch heuristic is evidence, not GT truth.
Only the PT object's price measurements change; no model is fitted here.
"""
from dataclasses import dataclass
import numpy as np
from .contracts import Context,ModuleResult,digest
from .pt_pool import prepare_expanded,extend_options
from .parent_pt_reactions import winner
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
from v5_band_diagnostic import auto_band
from v5_nested_pt_supervision import evidence

MODES=('assessment_legacy','before_launch')


@dataclass(frozen=True)
class PTObject:
    result: ModuleResult
    pair: object


def measure(context,parent,launch,selector,mode):
    if mode not in MODES:raise ValueError('Frozen PT cutoff mode required')
    if context.side!='long':
        return PTObject(ModuleResult('pt',context.key,'pt_object_scope_v1','missing_evidence',
            dict(reason='primary_PT_selector_is_long_only'),{}).validate(context),None)
    if not 1<=launch<=context.at:raise ValueError('Located launch must have a prior closed prefix')
    if parent is None:
        return PTObject(ModuleResult('pt',context.key,'pt_object_scope_v1','missing_evidence',
            dict(reason='missing_parent'),{}).validate(context),None)
    if not 0<=parent[0]<=parent[1]<=context.at:raise ValueError('Market parent outside assessment prefix')
    cutoff=context.at if mode=='assessment_legacy' else launch-1
    measurement=Context.freeze(context.dataset,cutoff,'long');end=min(parent[1],context.at-1 if mode=='assessment_legacy' else cutoff)
    if end-parent[0]<5:
        return PTObject(ModuleResult('pt',context.key,'pt_object_scope_v1','missing_evidence',
            dict(reason='price_window_shorter_than6',mode=mode,launch_hypothesis=launch),
            dict(market_parent=parent)).validate(context),None)
    window=[parent[0],end];rows=measurement.dataset['bars'];prior=auto_band(rows[window[0]:window[1]+1])
    if mode=='assessment_legacy':pair=prepare_expanded(measurement.dataset,f'{context.at}_long',parent=parent,wick=True)
    else:pair=extend_options(rows,rows[window[0]:window[1]+1],prior,tuple(window),wick=True)
    if not pair:
        return PTObject(ModuleResult('pt',context.key,'pt_object_scope_v1','missing_evidence',
            dict(reason='no_price_candidates',mode=mode),dict(market_parent=parent)).validate(context),None)
    center,unit=winner(pair,selector);opts,_=pair;i=int(np.argsort(selector.predict([o['x'] for o in opts]))[0]);chosen=opts[i];half=(prior[1]-prior[0])/2;band=[float(center-half),float(center+half)]
    vector=list(map(float,evidence(pair,selector)));assert len(vector)==45
    assert all(window[0]<=p<=window[1] for p in chosen['coords'])
    result=ModuleResult('pt',context.key,'pt_object_scope_v1','measured',dict(mode=mode,launch_hypothesis=launch,
        launch_source='unchanged_market_proposal_bars_heuristic',measurement_cutoff=cutoff,
        measurement_input_sha=digest(measurement.dataset),vector45=vector,selected_center=center,selected_band=band,
        selected_coords=list(map(int,chosen['coords'])),candidate_count=len(opts),unit=unit,
        scope='Fixed common parent; price object, selector units and visit age share this cutoff. No PT grade or independence certification.'),
        dict(market_parent=parent,price_window=window,normalization_window=[max(0,cutoff-63),cutoff])).validate(context)
    return PTObject(result,pair)


def produce(context,selector,mode):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected parent/launch cannot enter market-only PT production')
    if len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:raise ValueError('Closed assessment prefix required')
    structure=runtime.select_structure(dict(dataset=context.dataset,sha256=digest(context.dataset)),context.side)
    launch=len(context.dataset['bars'])-int(measure_entry(context.dataset['bars'],context.side)['proposal_bars'])
    return measure(context,structure['main'],launch,selector,mode)
