"""Detect the break of a confirmed swing floor or roof without crediting an inner move."""
from dataclasses import dataclass,asdict
from statistics import median

import numpy as np

from swing_reclaim import local_turns
from terminal_launch import launch_at


@dataclass(frozen=True)
class BrokenSwing:
    at: int
    side: str
    boundary: float
    pivot: int
    retreat: float
    cleared: float


def break_at(bars,at,side):
    if at<55:
        return None
    s=1 if side=='long' else -1
    o,h,l,c=np.array([[s*b[k] for b in bars] for k in
                       ('Open','High' if s==1 else 'Low','Low' if s==1 else 'High','Close')])
    unit=median(h[at-32:at]-l[at-32:at])
    travel=c[at]-c[at-1]
    if unit<=0 or travel<unit*.75 or c[at]<=o[at]:
        return None
    tops,bottoms=local_turns(h,l,at-45,at)
    known=[]
    after=float(min(c[at:]))
    for i in tops:
        if i>at-3 or c[at-1]>h[i] or after<h[i]-unit*.25 or c[at]-h[i]<unit*.25:
            continue
        if np.count_nonzero(c[at:]>h[i])<2:
            continue
        next_low=next((j for j in bottoms if j>i),None)
        if next_low is None or h[i]-l[next_low]<unit*2 or max(c[i+1:at])>h[i]:
            continue
        known.append(BrokenSwing(at,side,float(s*h[i]),i,float((h[i]-l[next_low])/unit),
                                float((c[at]-h[i])/unit)))
    return max(known,key=lambda b:(s*b.boundary,b.retreat,b.pivot),default=None)


def propose(bars,points,prior):
    end=len(bars)-1
    if prior[0]!=end or launch_at(bars,*prior) is not None or break_at(bars,*prior) is not None:
        return prior,{}
    alternatives=[r for at,side in points if end-9<=at<end and
                  (r:=break_at(bars,at,side)) is not None]
    if len({x.side for x in alternatives})!=1:
        return prior,{}
    s=1 if alternatives[0].side=='long' else -1
    winner=max(alternatives,key=lambda b:(s*b.boundary,b.retreat,b.cleared,-b.at))
    top='High' if s==1 else 'Low'
    lower='Low' if s==1 else 'High'
    last=bars[end]
    if winner.side==prior[1]:
        if s*last['Close']>s*bars[winner.at][top] or s*last[lower]<=s*winner.boundary:
            return prior,{}
    elif s*last[top]>max(s*b[top] for b in bars[winner.at:end]):
        if s*(last[top]-last['Close'])>=median(b['High']-b['Low'] for b in bars[-33:-1]):
            return prior,{}
    return (winner.at,winner.side),{'swing_break':asdict(winner)}
