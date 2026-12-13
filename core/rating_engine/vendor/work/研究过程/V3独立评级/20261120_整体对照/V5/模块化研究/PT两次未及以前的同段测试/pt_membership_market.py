"""Market-only old-test membership for the isolated PT review."""
from statistics import median
import numpy as np
from 完整离带 import new_tests

def measure(bars,start,end,band,unit):
    lo,hi=band
    if start>=end or unit<=0:return None
    earlier=new_tests(bars,start,end,band)
    last=next((i for i in range(end,start-1,-1) if bars[i]['High']>=lo-1e-8),None)
    near_lo=lo-2*unit
    first_away=next((i for i in range(last+1,end+1) if bars[i]['High']<near_lo),None) if last is not None else None
    probes=new_tests(bars,first_away+1,end,[near_lo,lo]) if first_away is not None else []
    return dict(start=start,end=end,unit=unit,band=list(band),confirmed_old=len(earlier),
                last_reach=last,left=first_away,lower_probes=probes,
                flag=len(earlier)>=2 and len(probes)>=2)

def describe(bars,w,end):
    mids=[(b['Open']+b['Close'])/2 for b in bars[:end+1]]
    points=[];start=w['left']
    for i,peak in enumerate(w['peaks']):
        cluster=w['contacts'][i]; assert min(cluster)<=peak<=max(cluster)
        # A group ends on its second consecutive full bar below the band.
        # The two confirmation bars immediately follow the final contact only if both were below.
        # Recover that confirmation separately from the market receipt in run().
        prior=start if not i else w['confirmed'][i-1]+1
        left=mids[prior:min(cluster)];right=mids[max(cluster)+1:end+1]
        rank=.5
        if left and right:
            level=median(left)
            rank=(sum(x<level for x in right)+.5*sum(x==level for x in right))/len(right)
        time=(peak-start)/max(end-start,1)
        points.append([time,rank])
    return points

def choose(X,w):
    if not len(X):return 0
    # Keep labels form 0,...,0,1,...,1. The log likelihood difference from
    # keeping everything is minus the cumulative retained-class log odds.
    logits=np.array(X)[:,:len(w)-1]@w[:-1]+w[-1]
    return int(np.argmin(np.r_[0.,np.cumsum(logits)]))
