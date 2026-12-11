"""Continuous spacing support of three completed geometric contact groups.

No gap threshold is chosen for grading. Evaluate every distinct grouping state
and return the largest supported contact-index gap divided by window length.
The geometric predicate keeps the existing half-unit departure/two-unit depth;
it deliberately does not assert approach/retained-close or semantic independence.
"""
import numpy as np


def state(rows,band,unit,gap):
    if gap<1:raise ValueError('Positive index gap required')
    lower,upper=band;high=np.asarray([r['High'] for r in rows]);low=np.asarray([r['Low'] for r in rows])
    touches=np.flatnonzero((high>=lower)&(low<=upper));groups=[]
    for value in touches:
        i=int(value);departed=bool(groups and np.any(high[groups[-1][-1]+1:i]<lower-unit*.5))
        if not groups or (departed and i-groups[-1][-1]>=gap):groups.append([])
        groups[-1].append(i)
    events=[]
    for j,group in enumerate(groups):
        end=groups[j+1][0] if j+1<len(groups) else len(rows)
        away=np.flatnonzero(high[group[-1]+1:end]<lower-unit*.5)
        if not len(away):continue
        first=group[-1]+1+int(away[0]);depth=float(((lower+upper)/2-min(low[first:end]))/unit)
        events.append(dict(contacts=group,away=first,depth=depth,strong_geometric_retreat=depth>=2.))
    return events


def measure(rows,band):
    if not rows or not band[0]<=band[1]:raise ValueError('Closed rows and an ordered band required')
    unit=max(float(np.median([r['High']-r['Low'] for r in rows])),1e-8)
    high=np.asarray([r['High'] for r in rows]);low=np.asarray([r['Low'] for r in rows]);lower,upper=band
    touches=np.flatnonzero((high>=lower)&(low<=upper))
    # A boundary between consecutive contacts exists iff its fixed index gap
    # meets the parameter and an actual departure occurred. Grouping changes
    # only immediately after one of these gaps. No monotonicity assumption for
    # the qualified-retreat count is needed: test all right-edge states.
    critical={1}
    for a,b in zip(touches,touches[1:]):
        if np.any(high[a+1:b]<lower-unit*.5):critical.add(int(b-a))
    curve=[];best=0
    for gap in sorted(critical):
        events=state(rows,band,unit,gap);count=sum(e['strong_geometric_retreat'] for e in events)
        curve.append(dict(index_gap=gap,completed_strong_geometric_groups=count))
        if count>=3:best=max(best,gap)
    return dict(value=best/len(rows),maximum_supported_index_gap=best,window_bars=len(rows),unit=unit,
        curve=curve,required_groups=3,
        interpretation='Geometric spacing persistence, not certified independent tests or a grade.')
