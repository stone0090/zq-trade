"""A fixed relative-time grouping hypothesis for the new wide context only.

Keep the old contact, retained-close and two-unit low-retreat predicates. Add an
index-distance condition between the last contact and the next contact: at least
ceil(10% of the closed proof-window length). This is not a teacher threshold.
"""
from math import ceil
import numpy as np

FRACTION=.1


def tests(rows,band,unit):
    lower,upper=band;high=np.asarray([r['High'] for r in rows]);low=np.asarray([r['Low'] for r in rows]);close=np.asarray([r['Close'] for r in rows])
    eps=max(abs(upper),1)*1e-8;gap=max(1,int(ceil(len(rows)*FRACTION)))
    touches=np.flatnonzero((high>=lower-eps)&(low<=upper+eps));groups=[]
    for value in touches:
        i=int(value)
        departed=bool(groups and np.any(high[groups[-1][-1]+1:i]<lower-unit*.5))
        apart=bool(groups and i-groups[-1][-1]>=gap)
        if not groups or (departed and apart):groups.append([])
        groups[-1].append(i)
    result=[]
    for j,group in enumerate(groups):
        peak=max(group,key=lambda i:high[i]);end=groups[j+1][0] if j+1<len(groups) else len(rows)
        away=np.flatnonzero(high[group[-1]+1:end]<lower-unit*.5)
        if not len(away):continue
        first=group[-1]+1+int(away[0]);depth=float((sum(band)/2-min(low[first:end]))/unit)
        approached=peak>0 and close[peak-1]<=upper+eps;retained=close[peak]<=upper+eps
        result.append(dict(peak=peak,away=first,depth=depth,approached=bool(approached),retained=bool(retained),
            accepted=bool(approached and retained and depth>=2.),contacts=group,
            minimum_contact_index_gap=gap,proof_window_bars=len(rows),time_fraction=FRACTION))
    return result
