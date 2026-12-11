"""Change only the head coordinate within the unchanged actual LK window.

Median3 close remains the level at the chosen coordinate. All turns, widths,
posthead formulas and local missing-value masks retain their original meaning.
"""
import numpy as np
from .contracts import Context,ModuleResult
from .lk_partial import partial,FEATURES
from .lk_observation import measure as observe
from .lk_posthead import enrich
from .lk_saved_candidate import FIELDS

VERSION='lk_interior_physical_head_coordinate_v1'


def measure(context,observation,mode='physical_low'):
    if mode not in ('legacy','physical_low'):raise ValueError('Named coordinate policy required')
    if context.parent is not None or context.launch is not None or len(context.dataset['bars'])!=context.at+1:
        raise ValueError('Blank closed assessment context required')
    if observation is None:return ModuleResult('lk',context.key,VERSION,'missing_evidence',dict(reason='missing_existing_observation',observation=None),{}).validate(context)
    if tuple(observation['facts'])!=FEATURES:raise ValueError('Original15 schema required')
    start,end=observation['span'];own=Context.freeze(context.dataset,context.at,context.side,(start,end))
    original=partial(own)
    if original is None:raise ValueError('Existing measurement no longer available')
    for key in ('span','head','peak','low','local_status','local_missing_reason'):
        if original.get(key)!=observation.get(key):raise ValueError('Foreign original observation coordinates or roles')
    np.testing.assert_allclose(list(original['facts'].values()),list(observation['facts'].values()),rtol=1e-12,atol=1e-12)
    rows=context.dataset['bars'][start:end+1];sign=1 if context.side=='long' else -1
    lows=np.asarray([b['Low'] if sign==1 else -b['High'] for b in rows]);physical=int(np.argmin(lows));old=observation['head']-start
    fallback=physical in (0,len(rows)-1)
    head=old if mode=='legacy' or fallback else physical
    policy='legacy_control' if mode=='legacy' else ('legacy_fallback_boundary_extreme' if fallback else 'interior_directed_low_extreme')
    if head==old:new=original
    else:
        r=observe(own);close=sign*np.asarray([b['Close'] for b in rows]);smooth=np.median(np.lib.stride_tricks.sliding_window_view(close,3),axis=1)
        unit=float(np.median([b['High']-b['Low'] for b in rows]));floor,roof=np.quantile(close,[.1,.9]);width=max(float(roof-floor),unit,1e-8)
        selected=next((p for p in reversed(r.facts['local_pullback_candidates']) if p['peak']>start+head and p['completed_recovery_window']),None)
        present=selected is not None
        if present:
            peak=selected['peak']-start;low=selected['low']-start;level=smooth[peak-1];bottom=smooth[low-1];depth=level-bottom;tail=close[low+1:];mid=(level+bottom)/2;rebounds=np.flatnonzero(tail>=mid)
            relapse=float(np.mean(tail[rebounds[0]:]<mid)) if len(rebounds) else 1.;last=tail[-min(8,len(tail)):]
            local=dict(shoulder_above_head=float((bottom-smooth[head-1])/width),giveback=float(depth/width),relative_duration=(len(close)-low)/(len(close)-head),recovery=float((np.median(last)-bottom)/depth),relapse=relapse,end_spread=float((np.quantile(last,.8)-np.quantile(last,.2))/width))
            base=dict(span=[start,end],head=start+head,peak=start+peak,low=start+low,facts=local)
        else:base=dict(span=[start,end],head=start+head,facts=dict.fromkeys(FIELDS,0.))
        new=enrich(base,context.dataset['bars'],context.side)
        new.update(facts={**new['facts'],'local_pullback_present':float(present)},local_status='measured' if present else 'missing_evidence',local_missing_reason=None if present else 'no_posthead_peak_low_with4_completed_bars',shoulder_coordinates='not_inferred')
    assert tuple(new['facts'])==FEATURES
    return ModuleResult('lk',context.key,VERSION,'measured',
        dict(observation=new,old_head=start+old,physical_extreme=start+physical,selected_head=start+head,coordinate_policy=policy,head_changed=head!=old,old15_control_reproduced=True,head_level_policy='Unchanged median of close[head-1:head+2]; not wick price',scope='Coordinate hypothesis only, not a certified head or complete shoulders'),
        dict(measurement=[start,end],selected_head_support=[start+head-1,start+head+1])).validate(context)
