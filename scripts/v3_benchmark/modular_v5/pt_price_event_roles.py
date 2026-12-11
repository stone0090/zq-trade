"""Separate contact, gap and body facts for a market-selected PT object.

The inherited launch hypothesis defines an observation window, not a verified
first entry. Reaching a historical object does not certify its structural
identity, independent tests, a grade or a tradable trigger.
"""
import numpy as np
from .contracts import ModuleResult

EPS=1e-9


def measure(context,price_object):
    if context.parent is not None or context.launch is not None:
        raise ValueError('Expected reference bounds cannot enter price-event roles')
    if len(context.dataset['bars'])!=context.at+1:
        raise ValueError('Exactly closed market prefix required')
    price_object.validate(context)
    if price_object.dimension!='pt':raise ValueError('PT object required')
    if price_object.status!='measured':
        return ModuleResult('pt',context.key,'pt_price_event_roles_v1','missing_evidence',
            dict(reason='selected_market_object_unobserved',object_status=price_object.status,
                object_reason=price_object.facts.get('reason')),{}).validate(context)
    f=price_object.facts;unit=float(f['unit']);center=float(f['selected_center']);band=list(map(float,f['selected_band']))
    if not np.isfinite([unit,center,*band]).all() or unit<=0 or not band[0]<=center<=band[1]:
        raise ValueError('Finite ordered actual price object and positive unit required')
    launch=int(f['launch_hypothesis'])
    if not 0<=launch<=context.at:raise ValueError('Inherited event window outside prefix')
    parent=price_object.spans.get('parent',price_object.spans.get('parent_hypothesis'))
    if parent is None:raise ValueError('Measured object needs its actual parent')
    sign=1 if context.side=='long' else -1;level=sign*center
    lower,upper=sorted(sign*p for p in band)
    bars=context.dataset['bars'];keys=('Open','High','Low','Close') if sign==1 else ('Open','Low','High','Close')
    raw=sign*np.asarray([[b[k] for b in bars] for k in keys],dtype=float)
    o,h,l,c=(raw-level)/unit;lo,hi=(np.asarray([lower,upper])-level)/unit
    def events(start,end):
        index=range(start,end+1)
        return dict(range_touch=[i for i in index if h[i]>=lo-EPS and l[i]<=hi+EPS],
            directional_range_reach_center=[i for i in index if h[i]>=-EPS],
            body_cross_center=[i for i in index if o[i]<=EPS<c[i]],
            body_cross_entire_band=[i for i in index if o[i]<lo-EPS and c[i]>hi+EPS],
            gap_above_center=[i for i in index if i>0 and c[i-1]<=EPS<o[i]],
            gap_above_entire_band=[i for i in index if i>0 and c[i-1]<lo-EPS and o[i]>hi+EPS])
    window=events(launch,context.at);current=events(context.at,context.at)
    historical=[i for i in range(parent[0],min(parent[1],launch-1)+1) if h[i]>=lo-EPS and l[i]<=hi+EPS]
    strict_body=[i for i in range(launch,context.at+1) if raw[0,i]<=level<raw[3,i]]
    strict_reach=[i for i in range(launch,context.at+1) if raw[1,i]>=level]
    facts=dict(selected_center=center,selected_band=band,unit=unit,launch_hypothesis=launch,
        event_window=window,current_bar=current,
        range_reached_band=bool(np.max(h[launch:])>=lo-EPS),
        range_reached_center=bool(window['directional_range_reach_center']),
        current_close_beyond_band=bool(c[-1]>hi+EPS),
        band_floor_above_event_extreme_units=float(max(0.,lo-np.max(h[launch:]))),
        last_pre_event_range_touch=historical[-1] if historical else None,
        last_pre_event_range_touch_age=context.at-historical[-1] if historical else None,
        strict_legacy_body_cross_center=strict_body,
        strict_legacy_range_reach_center=strict_reach,
        numerical_tolerance_in_units=EPS,
        scope='Observed quote events only. History touch is not an independent test; launch and selected object remain hypotheses, not certified trigger or structure.')
    return ModuleResult('pt',context.key,'pt_price_event_roles_v1','measured',facts,
        dict(event_hypothesis=[launch,context.at],selected_PT_parent=list(parent),
            price_history=[parent[0],min(parent[1],launch-1)] if parent[0]<=min(parent[1],launch-1) else None)).validate(context)
