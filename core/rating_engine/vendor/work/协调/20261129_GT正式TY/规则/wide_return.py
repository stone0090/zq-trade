from math import isclose
from statistics import median

def propose(m,p,o,f,predict):
    g=p['grades']
    if (o['ty']!='A' or o['bar']!=p['bar'] or o['entry_sha']!=p['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('S','A','B') for k in ('pt','lk')) or not o['span']):
        return None
    a,b=o['span']
    end=f['launch']
    if b!=end-1 or b-a+1<=4 or end<40:
        return None
    sign=1 if o['direction']=='long' else -1
    bars=m['bars']
    start=end-4
    prefix=bars[start-32:start]
    scale=median(abs(q['Close']-q['Open']) for q in prefix)
    c=[sign*q['Close'] for q in bars[start:end]]
    excursion=c[0]-c[1]
    # Last four closes move away from the launch, then return in two steps
    # and reach the earlier closing level. This is evidence of an unfinished
    # tail in the wider window, even when its mean fitted slope is low.
    if scale<=0 or not (excursion>scale and c[1]<c[2]<c[3] and c[3]>=c[0]):
        return None
    (index,)=tuple(i for i,k in enumerate(f['candidates']) if k['span']==[start,b])
    grade=predict(f['candidates'][index]['facts14'])
    if grade!='C':
        return None
    return dict(ty=grade,index=index,window=[start,b],prior_window=[a,b],
                closes=c,typical_body=scale,excursion=excursion)
