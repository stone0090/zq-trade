"""Prove that a launch comes from a newly entered and briefly settled price area."""
from statistics import median

import numpy as np

from scripts.v3_benchmark.v3_entry_events import measure_entry


def candidate(bars,at,side):
    if at<104:
        return []
    visible=bars[:at+1]
    stop=len(visible)-int(measure_entry(visible,side)['proposal_bars'])
    if stop<96:
        return []
    sign=1 if side=='long' else -1
    h,l,c=np.array([[sign*b[k] for b in visible[:stop]] for k in
                     ('High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    typical=median(h[-32:]-l[-32:])
    if typical<=0:
        return []
    output=[]
    for n in (5,9,14):
        # Both prices and wicks are retained where the right-hand close traded.
        lo,hi=float(min(l[-n:])),float(max(h[-n:]))
        width=hi-lo
        if width<typical or sign*visible[at]['Close']<=hi:
            continue
        tail=c[-n:]
        core=median(tail)
        variation=sum(abs(np.diff(tail)))
        if variation<=0 or abs(tail[-1]-tail[0])>variation*.66:
            continue
        if not any(a<0 and b>0 for a,b in zip(np.diff(tail),np.diff(tail)[1:])):
            continue
        a=stop-n
        reference=l[stop-90:a]
        # A real traded overlap below the current cap is meaningful. The
        # oldest slice must instead inhabit a completely different area.
        traded=np.flatnonzero(reference<=core)
        recent_start=stop-90+int(traded[0]) if len(traded) else a
        if stop-recent_start>3*n:
            continue
        before=l[stop-90:recent_start]
        if len(before)<32 or float(np.quantile(before,.25))<=hi+typical*.5:
            continue
        # The new area is entered from above in oriented coordinates.
        # Once inside, it must stay away from the oldest distribution.
        recent_cap=float(np.quantile(h[recent_start:stop],.75))
        if recent_cap>=float(np.quantile(before,.25)):
            continue
        output.append({'length':n,'maximum_counted':stop-recent_start,'range':[lo*sign,hi*sign],
                       'old_lower':float(np.quantile(before,.25)*sign)})
    return output


def short_evidence(bars,at,side):
    possible=candidate(bars,at,side)
    return {'fresh_balance':possible} if len(possible)>=2 else {}
