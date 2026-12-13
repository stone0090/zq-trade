from math import isclose
from statistics import median

def propose(m,p,o):
    g=p['grades']
    if (o['ty']!='A' or o['bar']!=p['bar'] or o['entry_sha']!=p['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('A','B','S') for k in ('pt','lk')) or not o['span']):
        return None
    a,b=o['span']; launch=o['launch']
    if b-a+1<=4 or b!=launch-1 or launch<40:
        return None
    sign=1 if o['direction']=='long' else -1
    prices=m['bars']
    x,y,z,w=(sign*q['Close'] for q in prices[launch-4:launch])
    typical=median(abs(q['Close']-q['Open']) for q in prices[launch-36:launch-4])
    if not (x-y>typical>0 and y<z<w and w>=x):
        return None
    wick='Low' if sign==1 else 'High'
    boundary=min(sign*q[wick] for q in prices[a:launch-3])
    retreat=sign*prices[launch-3][wick]
    if retreat<boundary:
        return None
    return dict(ty='B',tail=[a,b],closes=[x,y,z,w],typical_body=typical,
                prior_wick=boundary,excursion_wick=retreat)
