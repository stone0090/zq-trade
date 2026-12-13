from math import isclose
from statistics import median

READY={'A','B','S'}

def propose(m,p,raw,frame,predict):
    g=p['grades']
    if (g['dl']!='S' or g['sf'] not in ('1st','2nd')
            or any(g[k] not in READY for k in ('pt','lk')) or raw['ty']!='A'
            or raw['bar']!=p['bar'] or raw['entry_sha']!=p['entry_sha'] or not raw['span']):
        return None
    l,r=raw['span']
    if frame['launch']-r!=2:
        return None
    bars=m['bars']
    old=bars[l:r+1]
    lo=min(min(q['Open'],q['Close']) for q in old)
    hi=max(max(q['Open'],q['Close']) for q in old)
    wick_lo=min(q['Low'] for q in old)
    wick_hi=max(q['High'] for q in old)
    t=bars[r+1]
    if not lo<=t['Open']<=hi or lo<=t['Close']<=hi or not wick_lo<=t['Close']<=wick_hi:
        return None
    eligible=[(i,z) for i,z in enumerate(frame['candidates']) if z['span']==[l,r+1]]
    if not eligible:
        return None
    (i,z),=eligible
    g=predict(z['facts14'])
    if g!='B':
        return None
    return dict(index=i,window=z['span'],ty=g,prior_body=[lo,hi],prior_wick=[wick_lo,wick_hi],
                skipped_idx=r+1,skipped_open=t['Open'],skipped_close=t['Close'])
