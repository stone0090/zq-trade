from math import isclose
from statistics import median

def propose(m,p,o,f,predict):
    g=p['grades']
    if (o['ty']!='A' or o['bar']!=p['bar'] or o['entry_sha']!=p['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('A','B','S') for k in ('pt','lk')) or not o['span']):
        return None
    a,b=o['span']
    launch=o['launch']
    if b-a+1!=3 or b+1!=launch or launch<40:
        return None
    bars=m['bars']; start=launch-4
    sign=1 if o['direction']=='long' else -1
    line=[sign*q['Close'] for q in bars[start:launch]]
    first,second,third,last=line
    typical=median(abs(q['Close']-q['Open']) for q in bars[start-32:start])
    if not typical or not first>second>third or not third<last<first or first-third<=typical:
        return None
    choices=[i for i,c in enumerate(f['candidates']) if c['span']==[start,b]]
    if not choices:
        return None
    index,=choices
    return dict(ty='B',index=index,window=[start,b],closed_prices=line,typical_body=typical)
