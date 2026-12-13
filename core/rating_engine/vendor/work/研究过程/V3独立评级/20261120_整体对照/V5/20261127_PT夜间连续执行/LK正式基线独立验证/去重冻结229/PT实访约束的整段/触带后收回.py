"""Build LK whole-shape measurements between independent reactions at a fixed band."""
from itertools import groupby
from math import ceil, sqrt

import numpy as np

NAMES = ("available", "has_two_body_visits", "actual_visit_rate", "visited_after_midpoint",
         "duration_covered", "head_position", "adverse_head_depth", "head_coverage",
         "left_mid_to_pt", "right_mid_to_pt", "left_to_right_center", "left_to_right_width",
         "latest_after_contact", "terminal_core_distance", "terminal_move_to_band",
         "last_rejection_depth", "return_to_old_right", "recovery_body_coverage")


def visits(body, lower, upper, quote_low, quote_high):
    top, bottom = body.max(axis=1), body.min(axis=1)
    real = (top>=lower)&(bottom<=upper)
    rejection = (quote_high>=lower)&(quote_low<=upper)&(body[:,1]<lower)
    actual = real | rejection
    away = top < lower
    episodes=[]
    i=0
    crossing=False
    for kind, cluster in groupby(zip(actual.tolist(),away.tolist()), key=lambda x: 1 if x[0] else -1 if x[1] else 0):
        n=sum(1 for _ in cluster)
        if kind==1:
            if not episodes or crossing:
                episodes.append([i,i+n-1])
            else:
                episodes[-1][1]=i+n-1
            crossing=False
        elif kind==-1 and n>=2:
            crossing=True
        i+=n
    return episodes


def quantile(data):
    return np.quantile(data,[.25,.50,.75])


def describe(bars, span, direction, band):
    first,last=span
    tape=bars[first:last+1]
    n=len(tape)
    if n<16:
        return None
    unit=float(np.median([b["High"]-b["Low"] for b in tape]))
    if unit<=0:
        return None
    sign=1 if direction=="long" else -1
    raw=np.asarray([[b["Open"],b["Close"]] for b in tape])
    anchor=raw[0,0]
    scale=lambda x: np.rint(sign*(x-anchor)/unit*10**8)/10**8
    body=scale(raw)
    mid=body.mean(axis=1)
    lower,upper=sorted(scale(np.asarray(band)))
    highs,lows=np.asarray([[b["High"],b["Low"]] for b in tape]).T
    high,low=(scale(highs),scale(lows)) if sign>0 else (scale(lows),scale(highs))
    hits=visits(body,lower,upper,low,high)
    age=ceil(sqrt(n))
    terminal=mid[-age:]
    normalized=float(max(1.,np.quantile(mid,.90)-np.quantile(mid,.10)))
    data=dict(span=span,band=band,pt_reacted_visits=[[first+l,first+r] for l,r in hits])
    ending=float(np.median(terminal))
    if len(hits)<2:
        initial=np.zeros(len(NAMES))
        initial[0]=1.
        initial[2]=len(hits)/n
        initial[3]=bool(hits and hits[-1][-1]>=n/2)
        initial[13]=(lower-ending)/normalized
        initial[14]=float((terminal[-1]-terminal[0])/normalized)
        return dict(data,features=initial.tolist())
    left,right=hits[0],hits[-1]
    part=mid[left[-1]+1:right[0]]
    if not len(part):
        return None
    trough=left[-1]+1+int(np.argmin(part))
    early=mid[max(0,left[0]-age+1):left[-1]+1]
    late=mid[max(left[-1]+1,right[0]-age+1):right[-1]+1]
    q1,q2=quantile(early),quantile(late)
    left_window = [first+max(0,left[0]-age+1),first+left[-1]]
    right_window = [first+max(left[-1]+1,right[0]-age+1),first+right[-1]]
    last_left=right[-1]+1
    after=mid[last_left:]
    compare=bool(len(after) and min(after)<q2[1]<=max(after))
    deficit=max(0.,min(q1[1],q2[1])-float(mid[trough]))
    deep=np.mean(part<min(q1[1],q2[1])-deficit/2) if deficit else 0.
    # Use actual opening/closing travel to test recovery from the observed
    # trough to the late visit. One wick never fills the path.
    recovery = body[trough:right[0]+1]
    rung_lo, rung_hi = float(mid[trough]), float(q2[1])
    rungs=np.linspace(rung_lo,rung_hi,9)[1:-1]
    crossed=((recovery[:,0,None]<rungs)&(recovery[:,1,None]>=rungs)).any(axis=0)
    v=[1.,1.,len(hits)/n,float(right[-1]>=n/2),(right[-1]-left[0]+1)/n,
       (trough-left[-1])/max(1,right[0]-left[-1]),deficit/normalized,float(deep),
       (lower-q1[1])/normalized,(lower-q2[1])/normalized,(q2[1]-q1[1])/normalized,
       ((q2[2]-q2[0])-(q1[2]-q1[0]))/normalized, len(after)/n,
       (lower-ending)/normalized,(terminal[-1]-terminal[0])/normalized,
       (q2[1]-float(min(after)))/normalized if len(after) else 0.,
       float(compare),float(crossed.mean()) if rung_hi>rung_lo else 0.]
    data.update(left=left_window,head=first+trough,right=right_window,after_contact=len(after))
    return dict(data,features=list(map(float,v)))


def alternative(bars,span,side,band):
    l,r=span
    tape=bars[l:l+(r-l+2)//2]
    if not tape:
        return None
    mids=[(q["Open"]+q["Close"])/2 for q in tape]
    c=float(np.quantile(mids,.75 if side=="long" else .25))
    width=abs(band[1]-band[0])
    return [c-width/2,c+width/2]
