"""Separate a new consolidation from an earlier visit to the same prices."""
from dataclasses import asdict, dataclass

import numpy as np

from scripts.v3_benchmark.v3_entry_events import measure_entry


@dataclass(frozen=True)
class Detachment:
    length: int
    shape: str
    direction: str
    latest_range: tuple[float,float]
    prior_support_length: int
    absence_length: int
    first_inside: int


def detached(bars,at,side):
    """Measure a spent price run, followed by separate tests of the current area."""
    if at<101:
        return []
    prefix=bars[:at+1]
    launch=len(prefix)-int(measure_entry(prefix,side)['proposal_bars'])
    if launch<96:
        return []
    h,l,c=np.array([[b[k] for b in prefix[:launch]] for k in ('High','Low','Close')])
    unit=float(np.median(h[-32:]-l[-32:]))
    if unit<=0:
        return []
    out=[]
    for w in (6,12,24):
        lower=float(min(l[-w:]))
        upper=float(max(h[-w:]))
        if upper<=lower:
            continue
        shape = 'up' if c[-1]>c[-w] else 'down'
        width=upper-lower
        middle=(lower+upper)/2
        tests=c[-w:]>middle
        if np.count_nonzero(tests[1:]!=tests[:-1])<2:
            continue
        close=prefix[at]['Close']
        if (side=='long' and close<=upper) or (side=='short' and close>=lower):
            continue
        # A prior price can be revisited, but a full intervening swing where
        # even the nearest wick stayed clear cannot count as consolidation.
        before=np.where(l[:-w]>upper+unit*.5,1,np.where(h[:-w]<lower-unit*.5,-1,0))
        marks=np.r_[0,np.flatnonzero(before[1:]!=before[:-1])+1,len(before)]
        spans=[(int(a),int(b),int(before[a])) for a,b in zip(marks[:-1],marks[1:])
               if before[a]!=0 and b-a>=w]
        if not spans:
            continue
        prev,end,away=spans[-1]
        if launch-end>=90:
            continue
        if (away==1 and side!='long') or (away==-1 and side!='short'):
            continue
        # The separated leg must move at least the height of the new region.
        if max(c[prev:end])-min(c[prev:end]) < width:
            continue
        out.append(Detachment(w,shape,'higher' if away==1 else 'lower',(lower,upper),
                              launch-end,end-prev,end))
    return out


def short_evidence(bars,at,side):
    candidates=detached(bars,at,side)
    return {'detached_range':[asdict(x) for x in candidates]} if len(candidates)>=2 else {}
