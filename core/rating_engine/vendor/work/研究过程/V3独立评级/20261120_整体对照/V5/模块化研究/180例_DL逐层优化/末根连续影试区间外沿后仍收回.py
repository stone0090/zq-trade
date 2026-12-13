from 基于固定入口的独立选点评分 import test_points


def choose(bars,t,s,coords):
    sign=1 if s=='long' else -1;hi='High' if sign==1 else 'Low'
    h=[sign*b[hi] for b in bars];c=[sign*b['Close'] for b in bars]
    other='short' if s=='long' else 'long';edge=max(h[t-90:t]);old=max(h[t-91:t-1])
    opts={a:(t,s) for a in ('rejected','two_probes','two_settles','step')}
    if t!=len(bars)-1 or not any(z[:2]==[t,other] for z in coords) or not c[t]<edge<h[t]:return opts,{}
    for a in opts:
        if a!='rejected' and not h[t-1]>old:continue
        if a in ('two_settles','step') and not c[t-1]<old:continue
        if a=='step' and not (c[t-2]<c[t-1]<c[t]):continue
        opts[a]=(t,other)
    return opts,dict(edge=edge,prior=old)
if __name__=='__main__':test_points('双次突破间回测原低点完整180例.json','连续影试收回整段外沿时的方向',choose)
