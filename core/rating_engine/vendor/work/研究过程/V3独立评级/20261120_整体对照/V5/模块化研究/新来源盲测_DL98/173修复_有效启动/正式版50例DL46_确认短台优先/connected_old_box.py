"""Prove 90 completed bars in the same price box from recurrent opposite-side reactions."""
from statistics import median

import numpy as np

from outer_close_clock import crosses
from swing_reclaim import local_turns


def mature_box(bars, at, side):
    if at < 96:
        return {}
    sign = 1 if side=='long' else -1
    h,l,c = np.asarray([[sign*b[k] for b in bars[:at+1]] for k in (
        'High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    unit = median(h[at-32:at]-l[at-32:at])
    if unit <= 0:
        return {}
    _, floors = local_turns(h,l,max(0,at-180),at)
    for crossed in crosses(bars[:at+1],at,side,{at}):
        outer = sign*crossed['quote']
        for i in floors:
            if at-i<90 or h[i]>=outer-unit*3:
                continue
            inward = l[i]
            if np.any(c[i:at]<inward-unit):
                continue
            revisits = [k for k in floors if k>i and abs(l[k]-inward)<=unit/2]
            if len(revisits)<2:
                continue
            most_recent = revisits[-1]
            if most_recent-i<45 or not i < crossed['first_test'] < most_recent < crossed['last_test']:
                continue
            boundaries = [i,*revisits]
            if not all(max(c[a:b+1])>=inward+(outer-inward)*.5 for a,b in zip(boundaries,boundaries[1:])):
                continue
            return {'outer':crossed['quote'],'other':float(sign*inward), 'span':at-i,
                    'three_opposite_reactions':boundaries}
    return {}
