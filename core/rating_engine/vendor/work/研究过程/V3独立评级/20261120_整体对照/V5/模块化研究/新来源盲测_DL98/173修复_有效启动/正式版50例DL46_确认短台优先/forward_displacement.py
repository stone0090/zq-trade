"""Identify a settled short range formed beyond a preceding trend's price band."""
from statistics import median

import numpy as np

from scripts.v3_benchmark.v3_entry_events import measure_entry


def evidence(bars, at, side):
    if at<96:
        return []
    visible=bars[:at+1]
    stop=len(visible)-int(measure_entry(visible,side)['proposal_bars'])
    if stop<90:
        return []
    sign=1 if side=='long' else -1
    h,l,c=np.array([[sign*b[k] for b in visible[:stop]] for k in
                    ('High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    span=median(h[-32:]-l[-32:])
    if span<=0:
        return []
    output=[]
    for n in (5,9,14):
        lower,upper=float(min(l[-n:])),float(max(h[-n:]))
        if sign*visible[at]['Close']<=upper:
            continue
        tail=c[-n:]
        diffs=np.diff(tail)
        if not (np.any(diffs<0) and np.any(diffs>0)):
            continue
        if abs(tail[-1]-tail[0])>sum(abs(diffs))*.66:
            continue
        core=float(median(tail))
        touched=np.flatnonzero(h[stop-90:stop-n]>=core)
        oldest=stop-90+int(touched[0]) if len(touched) else stop-n
        if stop-oldest>3*n:
            continue
        earlier=h[stop-90:oldest]
        if len(earlier)<32 or max(earlier)>=core or float(np.quantile(earlier,.75))>=lower-span*.5:
            continue
        recent_floor=float(np.quantile(l[oldest:stop],.25))
        if recent_floor<=float(np.quantile(earlier,.75)):
            continue
        output.append(dict(window=n,age=stop-oldest,separation=float((recent_floor-np.quantile(earlier,.75))/span)))
    return output
