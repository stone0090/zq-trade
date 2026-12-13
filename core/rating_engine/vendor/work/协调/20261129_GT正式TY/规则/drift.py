from math import isclose
from statistics import median

def evidence(m,p,o):
    g=p['grades']
    if (o['ty']!='A' or p['bar']!=o['bar'] or p['entry_sha']!=o['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('S','A','B') for k in ('pt','lk')) or not o['span']):
        return {}
    sign=1 if o['direction']=='long' else -1
    bars=m['bars']
    a,b=o['span']
    launch=o['launch']
    ans={}
    if launch==o['bar']==len(bars)-1 and b-a+1==3 and b==launch-1:
        closes=[sign*q['Close'] for q in bars[launch-5:launch+1]]
        changes=[z-x for x,z in zip(closes,closes[1:])]
        final=bars[launch]
        early=b-a+1
        if (len(closes)==6 and all(z<=0 for z in changes) and sum(z<0 for z in changes)>=4
                and sign*final['Close']<sign*final['Open']
                and final['Close']==final['Low' if sign==1 else 'High']):
            ans['pending_recurring_adverse']=dict(ty='未形成',tail=[a,b],closes=closes,at=launch)
    # Compare the last still-not-launched bar with the other bars of this
    # same tail. A body that opens within and closes adversely outside
    # their real-body corridor, but still inside their prior wick range,
    # can indicate an ordinary grade with visible end-of-tail dispersion.
    final=launch-1
    if b-a+1>=4 and final in (b,b+1):
        area=bars[a:final]
        low=min(sign*q[k] for q in area for k in ('Open','Close'))
        high=max(sign*q[k] for q in area for k in ('Open','Close'))
        wick=min(sign*q['Low' if sign==1 else 'High'] for q in area)
        bar=bars[final]
        c,v=sign*bar['Close'],sign*bar['Open']
        if wick<=c<low<=v<=high:
            ans['same_wick_adverse_finish']=dict(ty='B',tail=[a,b],last=final,body=[low,high],
                       wick=wick,open=v,close=c)
    return ans
