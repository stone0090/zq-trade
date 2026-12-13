from math import isclose
from statistics import median

def propose(m,p,o,f,predict):
    g=p['grades']
    if (o['ty']!='A' or o['bar']!=p['bar'] or o['entry_sha']!=p['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('A','B','S') for k in ('pt','lk')) or not o['span']):
        return None
    a,b=o['span']
    if b-a+1<4 or b+2!=o['launch']:
        return None
    bars=m['bars']
    side=1 if o['direction']=='long' else -1
    band=[side*q[k] for q in bars[a:b+1] for k in ('Open','Close')]
    low,high=min(band),max(band)
    wick=min(side*q['Low' if side==1 else 'High'] for q in bars[a:b+1])
    t=bars[b+1]
    start,stop=side*t['Open'],side*t['Close']
    if not wick<=stop<low<=start<=high:
        return None
    longer=[(i,v) for i,v in enumerate(f['candidates']) if v['span']==[a,b+1]]
    if not longer:
        return None
    (i,w),=longer
    return dict(ty='B',index=i,window=w['span'],skipped=b+1,body_band=[low,high],
                wick_edge=wick,open=start,close=stop)
