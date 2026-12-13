"""Find crossed quotes that previously caused two separately completed reactions."""
from dataclasses import dataclass

import numpy as np

from 旧层脱离到当前新价位的最大根数 import visits


@dataclass(frozen=True)
class CrossedLevel:
    edge: float
    first_test: int
    last_test: int
    approach: str


def crossed_levels(bars, at, side, lookback):
    if at<32:
        return []
    sign = 1 if side=='long' else -1
    h=np.asarray([sign*b['High' if sign==1 else 'Low'] for b in bars[:at+1]])
    l=np.asarray([sign*b['Low' if sign==1 else 'High'] for b in bars[:at+1]])
    c=np.asarray([sign*b['Close'] for b in bars[:at+1]])
    prev=np.r_[c[0],c[:-1]]
    unit=float(np.median(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))[at-32:at]))
    if unit<=0 or c[at]<=c[at-1]:
        return []
    start=max(0,at-lookback)
    prices=np.unique(np.r_[l[start:at],h[start:at],c[start:at]])
    prices=prices[(c[at-1]<=prices)&(prices<c[at])]
    result=[]
    for q in prices:
        for a,approach in ((1,'from_inside'),(-1,'from_outside')):
            hi,lo=(h,l) if a==1 else (-l,-h)
            evidence=visits(hi,lo,a*c,start,at-1,a*float(q),unit,.5)
            if len(evidence)>=2:
                result.append(CrossedLevel(sign*float(q),evidence[-2][1],evidence[-1][1],approach))
    return result
