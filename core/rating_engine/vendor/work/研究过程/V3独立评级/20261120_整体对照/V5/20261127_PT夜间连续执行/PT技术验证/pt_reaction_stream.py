"""PT events from one nominated band and the chronology of closed candles.

The caller supplies a signed price band and price scale. No grades, sample
identifiers, confirmation after the cutoff, or assumed intra-bar wick order.
"""
from math import isfinite


def measure(rows,band,unit):
    lo,hi=band
    if not all(isfinite(v) for v in (lo,hi,unit)) or lo>hi or unit<=0:
        raise ValueError('Use one finite ordered band and a positive quote scale')
    center=(lo+hi)/2
    eps=max(unit*1e-8,1e-12)
    retreat_price=center-2*unit
    first_release=None
    consecutive_outside=0
    era=0
    full_outside_seen=False
    last_detached=None
    running=None
    completed=[]
    transitions=[]

    for j,q in enumerate(rows):
        o,h,l,c=(q[k] for k in ('Open','High','Low','Close'))
        touches=h>=lo-eps and l<=hi+eps
        outside=l>hi+eps
        inside=h<lo-eps
        holds_outside=c>hi+eps
        if holds_outside:
            if not consecutive_outside:
                first_release=j
                full_outside_seen=False
            consecutive_outside+=1
            full_outside_seen=full_outside_seen or outside
        else:
            consecutive_outside=0
            full_outside_seen=False

        if touches:
            if running is None:
                from_inside=o<=hi+eps and (last_detached=='inside' or (
                    last_detached is None and o<lo-eps))
                from_outside=last_detached=='outside' or o>hi+eps
                arrival='interior' if from_inside else 'returning' if from_outside else 'unknown'
                running=dict(first=j,era=era,arrival=arrival,peak=None,
                             contacts=[],outside_closes=[],gap_release=False,deep_wick=False)
            running['contacts'].append(j)
            if holds_outside:
                running['outside_closes'].append(j)
            peak=running['peak']
            if o<=hi+eps and c<=hi+eps and (peak is None or h>rows[peak]['High']):
                running['peak']=j

        if outside:
            if running is not None and consecutive_outside==1:
                running['gap_release']=True
            last_detached='outside'
        elif inside:
            last_detached='inside'

        if full_outside_seen and consecutive_outside>=2 and (
                not transitions or transitions[-1]['release_start']!=first_release):
            era+=1
            transitions.append(dict(release_start=first_release,confirmed=j,era=era))
            if running is not None:
                completed.append({**running,'away':None,'completed_at':j,
                                  'accepted':False,'kind':'established_outer_side'})
                running=None
            continue

        if running is None or not inside:
            continue
        if l<=retreat_price+eps:
            running['deep_wick']=True
        if h>=lo-unit*.5+eps or c>retreat_price+eps:
            continue

        from_inside=running['arrival']=='interior'
        valid=from_inside and running['peak'] is not None and not running['gap_release']
        held=bool(running['outside_closes'])
        kind='closed_rejection' if valid and not held else (
            'closed_rejection_with_incursion' if valid else 'not_an_inside_test')
        completed.append({**running,'away':j,'completed_at':j,'accepted':bool(valid and not held),
                          'kind':kind,'retreat_closed_units':(center-c)/unit})
        running=None
    return dict(events=completed,transitions=transitions,pending=running,
                standard=[g for g in completed if g['accepted']],
                with_incursion=[g for g in completed if g['kind']=='closed_rejection_with_incursion'],
                final_established_side=last_detached,final_era=era)
