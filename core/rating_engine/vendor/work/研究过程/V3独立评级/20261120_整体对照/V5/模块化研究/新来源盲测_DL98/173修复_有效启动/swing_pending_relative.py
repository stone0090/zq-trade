"""Read a pending direction from a complete reclaim of the preceding swing."""
from statistics import median

import numpy as np

from swing_reclaim import local_turns


def pending(bars,side):
    end=len(bars)-1
    if end<48:
        return {}
    s=1 if side=='long' else -1
    h,l,c=np.array([[s*b[k] for b in bars] for k in
                       ('High' if s==1 else 'Low','Low' if s==1 else 'High','Close')])
    unit=median(h[end-32:end]-l[end-32:end])
    if unit<=0:
        return {}
    tops,bottoms=local_turns(h,l,end-38,end+1)
    lows=[i for i in bottoms if i>=end-18 and l[i]<=min(l[i-8:i]) and l[i]<min(l[i+1:])]
    if not lows:
        return {}
    turn=lows[-1]
    recent_tops=[i for i in tops if turn-18<=i<turn]
    if not recent_tops:
        return {}
    former_top=recent_tops[-1]
    earlier_bottoms=[i for i in bottoms if former_top-18<=i<former_top]
    if not earlier_bottoms:
        return {}
    former_low=earlier_bottoms[-1]
    peak=turn+int(np.argmax(c[turn:end]))
    if peak-turn<2 or h[peak]<h[former_top] or c[end]>=h[former_top]:
        return {}
    bounce=h[peak]-l[turn]
    if bounce<=h[former_top]-l[former_low] or min(l[peak+1:])<=l[turn]+unit:
        return {}
    if c[end]<=l[former_low]:
        return {}
    # A genuine full-range gap that stayed outside is its own older entry.
    if any(l[i]>h[i-1]+unit*.5 and min(c[i:])>h[i-1] for i in range(turn+1,peak+1)):
        return {}
    return {'prior_trough':former_low,'prior_roof':former_top,'new_trough':turn,
            'reclaim':peak,'edge':float(s*h[former_top]),'retrace':float((h[peak]-c[end])/unit)}
