"""Locate a powerful recent entry even when its preceding adjustment was short."""
from dataclasses import asdict, dataclass
from statistics import median

import numpy as np


@dataclass(frozen=True)
class Impulse:
    at: int
    direction: str
    level: float
    windows: tuple[int,...]
    impulse: float
    remaining: float


def detect(bars,t,side):
    if t<32:
        return None
    sign=1 if side=='long' else -1
    o,h,l,c=np.array([[sign*b[k] for b in bars] for k in
                       ('Open','High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    unit=median(h[t-32:t]-l[t-32:t])
    if unit<=0:
        return None
    travel=c[t]-c[t-1]
    if travel<unit*2 or c[t]-o[t]<unit or c[t]<(h[t]+l[t])/2:
        return None
    levels=[]
    for w in (3,6,12,24):
        start=t-w
        bound=float(np.quantile(h[start:t],.85))
        if c[t-1]>bound or c[t]<bound+.25*unit or np.any(c[t:]<=bound):
            continue
        levels.append((w,bound))
    if len(levels)<2:
        return None
    bound=max(x[1] for x in levels)
    return Impulse(t,side,bound*sign,tuple(w for w,_ in levels),float(travel/unit),
                   float((min(c[t:])-bound)/unit))


def propose(bars,points,prior):
    cutoff=len(bars)-1
    at,side=prior
    if at!=cutoff or detect(bars,at,side) is not None:
        return prior,{}
    candidates=[h for i,s in points if cutoff-9<=i<cutoff
                and (h:=detect(bars,i,s)) is not None]
    if len({x.direction for x in candidates})!=1:
        return prior,{}
    winner=max(candidates,key=lambda v:(len(v.windows),v.remaining,v.impulse,-v.at))
    sign=1 if winner.direction=='long' else -1
    ext='High' if sign==1 else 'Low'
    last=bars[-1]
    if side==winner.direction:
        if sign*last['Close']>sign*bars[winner.at][ext]:
            return prior,{}
    else:
        unit=median(b['High']-b['Low'] for b in bars[-33:-1])
        if sign*last[ext]>max(sign*b[ext] for b in bars[winner.at:-1]) and sign*(last[ext]-last['Close'])>=unit:
            return prior,{}
    return (winner.at,winner.direction), {'terminal_impulse':asdict(winner)}
