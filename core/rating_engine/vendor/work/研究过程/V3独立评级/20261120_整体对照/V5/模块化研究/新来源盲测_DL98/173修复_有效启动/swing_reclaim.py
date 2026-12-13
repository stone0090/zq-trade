"""Recognize a reclaimed lower high and a still-pending pullback."""
from statistics import median

import numpy as np


def local_turns(high,low,start,stop):
    tops, bottoms = [], []
    for i in range(max(2,start),stop-2):
        if high[i]>=max(high[i-2:i+3]) and high[i]>max(high[i-2:i]):
            tops.append(i)
        if low[i]<=min(low[i-2:i+3]) and low[i]<min(low[i-2:i]):
            bottoms.append(i)
    return tops,bottoms


def pending_side(bars,side):
    end=len(bars)-1
    if end<48:
        return {}
    sign=1 if side=='long' else -1
    h,l,c=np.array([[sign*b[k] for b in bars] for k in
                       ('High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    unit=median(h[-32:]-l[-32:])
    if unit<=0:
        return {}
    tops,bottoms=local_turns(h,l,end-38,end+1)
    lows=[i for i in bottoms if i>=end-18 and l[i]<=min(l[i-8:i]) and l[i]<min(l[i+1:])]
    if not lows:
        return {}
    turn=lows[-1]
    older=[i for i in tops if turn-18<=i<turn]
    if not older:
        return {}
    remembered=older[-1]
    peak=turn+int(np.argmax(h[turn:]))
    if peak==end or peak-turn<2:
        return {}
    if h[peak]<h[remembered] or max(c[turn:peak+1])<c[remembered]:
        return {}
    if h[peak]-l[turn]<3*unit or c[end]<=l[turn]+unit or c[end]>=h[peak]:
        return {}
    # Previous declining lows/lower high were absorbed; the prevailing
    # side has a higher floor after reclaim even though its edge is pending.
    after=l[peak+1:]
    if min(after)<=l[turn] or min(after)<l[turn]+unit:
        return {}
    return {'trough':turn,'earlier_high':remembered,'reclaim_high':peak,'lower':float(l[turn]*sign),
            'edge':float(h[peak]*sign),'pullback_floor':float(min(after)*sign)}
