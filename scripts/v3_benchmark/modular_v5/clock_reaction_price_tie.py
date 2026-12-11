"""Numeric tie correction for the geometric price clock fact; original source retained.

The raw parent is unfitted geometry, not a certified DL interval. Reaction
proposals inherit the fixed numeric geometry; they do not prove semantic PT A.
Selection is nearest to the assessment close, with a deterministic recency tie.
Missing facts stay missing and map to native HGB NaN only at the model boundary.
"""
from copy import deepcopy
import numpy as np
from .contracts import Context,ModuleResult
from .clock_parent_span import assess as parent_assess
from .pt_reaction_numeric import proposals

FEATURE='close_distance_to_nearest_pre_candidate_reaction_price_in_prior40_units_numeric_tie_v2'


def select_nearest(choices,close,unit):
    return min(choices,key=lambda r:(round(abs(close-r['center'])/unit,9),-r['pivots'][-1],r['center']))


def measure(context,parent):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds cannot enter clock evidence')
    if context.at<40:raise ValueError('Forty prior closed bars required')
    if parent is None:
        return ModuleResult('pt',context.key,FEATURE,'missing_evidence',dict(value=None,reason='missing_raw_pre_candidate_parent'),{}).validate(context)
    start,end=parent
    if not 0<=start<=end<context.at:raise ValueError('Raw parent must end before candidate')
    sign=1 if context.side=='long' else -1
    # Signed coordinates are internal geometry only; returned price bands are
    # mapped back to actual prices and associated with the actual input context.
    ds=deepcopy(context.dataset)
    if sign<0:
        for bar in ds['bars']:
            o,h,l,c=(bar[k] for k in ('Open','High','Low','Close'))
            bar.update(Open=-o,High=-l,Low=-h,Close=-c)
    oriented=Context.freeze(ds,context.at,'long');choices=proposals(oriented,parent,context.at)
    if not choices:
        return ModuleResult('pt',context.key,FEATURE,'missing_evidence',dict(value=None,reason='no_completed_geometric_reaction_proposal',
            candidate_at=context.at,measurement_cutoff=end),dict(parent=list(parent))).validate(context)
    close=float(oriented.dataset['bars'][-1]['Close'])
    prior=context.dataset['bars'][context.at-40:context.at];unit=max(float(np.median([b['High']-b['Low'] for b in prior])),1e-8)
    selected=select_nearest(choices,close,unit)
    price=float(sign*selected['center']);band=sorted(float(sign*x) for x in selected['band']);value=float((close-selected['center'])/unit)
    facts=dict(value=value,selected_center=price,selected_band=band,selected_pivots=selected['pivots'],proposal_count=len(choices),
        candidate_at=context.at,measurement_cutoff=end,prior40_unit=unit,selection='nearest_signed_close_in_unit_grid1e-9_then_latest_pivot_then_price',
        scope='Geometric price hypothesis only, no grade input or PT/DL certification; candidate candle may reach the object but cannot become a prior reaction.')
    return ModuleResult('pt',context.key,FEATURE,'measured',facts,dict(parent=list(parent),normalization=[context.at-40,context.at-1])).validate(context)


def assess(context):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds cannot enter clock evidence')
    return measure(context,parent_assess(context).spans.get('parent'))


def enrich(dataset,coords,old):
    old=np.asarray(old)
    if old.shape!=(len(coords),16) or not np.isfinite(old).all():raise ValueError('Aligned frozen16 clock matrix required')
    extra=[assess(Context.freeze(dataset,int(c[0]),c[1])).facts['value'] for c in coords]
    return np.column_stack((old,np.asarray([np.nan if v is None else v for v in extra],dtype=float)))
