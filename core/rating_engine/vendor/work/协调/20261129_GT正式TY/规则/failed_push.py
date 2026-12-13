from math import isclose
from statistics import median

def propose(m,p,o):
    g=p['grades']
    if (o['ty']!='A' or o['bar']!=p['bar'] or o['entry_sha']!=p['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('A','B','S') for k in ('pt','lk')) or not o['span']):
        return None
    a,b=o['span']
    launch=o['launch']
    if b-a+1<4 or b!=launch-1 or launch<40:
        return None
    sign=1 if o['direction']=='long' else -1
    bars=m['bars']
    first,second,third,last=(sign*q['Close'] for q in bars[launch-4:launch])
    typical=median(abs(q['Close']-q['Open']) for q in bars[launch-36:launch-4])
    if not (0<typical<second-first and second>third>last and last<first):
        return None
    earlier=bars[a:b]
    edge=min(sign*q[k] for q in earlier for k in ('Open','Close'))
    wick=min(sign*q['Low' if sign==1 else 'High'] for q in earlier)
    if not wick<=last<edge:
        return None
    return dict(ty='B',tail=[a,b],closes=[first,second,third,last],typical_body=typical,
                prior_body_edge=edge,prior_wick_edge=wick)
