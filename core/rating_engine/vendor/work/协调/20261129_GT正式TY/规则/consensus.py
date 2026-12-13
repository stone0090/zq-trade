from math import isclose
from statistics import median

def propose(m,p,o,f,predict):
    g=p['grades']
    if (o['ty']!='A' or o['bar']!=p['bar'] or o['entry_sha']!=p['entry_sha']
            or g['dl']!='S' or g['sf'] not in ('1st','2nd')
            or any(g[k] not in ('A','B','S') for k in ('pt','lk')) or not o['span']):
        return None
    a,b=o['span']
    launch=o['launch']
    if b-a+1<4 or b+2!=launch:
        return None
    bars=m['bars']
    price=bars[b+1]
    interval=bars[a:b+1]
    low=min(q['Low'] for q in interval)
    high=max(q['High'] for q in interval)
    if not low<=price['Close']<=high:
        return None
    candidates=[]
    for i,opt in enumerate(f['candidates']):
        s,e=opt['span']
        if e!=launch-1 or e-s+1<4:
            continue
        rating=predict(opt['facts14'])
        if rating in ('A','B','S'):
            candidates.append((opt['strength'],i,rating))
    if len(candidates)<2 or any(g!='B' for _,_,g in candidates):
        return None
    _,i,g=max(candidates)
    return dict(index=i,ty=g,window=f['candidates'][i]['span'],gap=b+1,
                settled_close=price['Close'],old_range=[low,high],
                prior_agreement=len(candidates))
