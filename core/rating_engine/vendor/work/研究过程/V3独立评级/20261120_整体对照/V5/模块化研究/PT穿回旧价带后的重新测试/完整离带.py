"""A market-only post-return episode needs two consecutive fully detached candles."""
from pt_market_departure import completed,round_trip
import numpy as np


def new_tests(bars,start,end,band):
    lo,hi=band
    eps=max(abs(hi),1)*1e-8
    group=[];away=0;result=[]
    for i in range(start,end+1):
        b=bars[i]
        if b['High']>=lo-eps and b['Low']<=hi+eps:
            group.append(i)
            away=0
        elif group and b['High']<lo-eps:
            away+=1
            if away==2:
                qualified=[j for j in group if j>0 and bars[j-1]['Close']<=hi+eps and bars[j]['Close']<=hi+eps]
                if qualified:result.append(dict(contacts=list(group),peak=max(qualified,key=lambda j:bars[j]['High']),confirmed=i))
                group=[];away=0
        else:
            away=0
    return result


def measure(bars,start,end,band):
    if end<=start:return None
    trip=round_trip(bars[start:end+1],*band)
    if trip is None:return dict(qualifies=False,trip=None)
    cross,back=(start+x for x in trip)
    unit=float(np.median([r['High']-r['Low'] for r in bars[max(start,end-63):end+1]]))
    if unit<=0:return dict(qualifies=False,trip=None)
    old=completed(bars,start,cross-1,band,unit)
    new=new_tests(bars,back+1,end,band)
    return dict(qualifies=len(old)>=3 and len(new)<2,trip=[cross,back],old=old,fresh=new)
