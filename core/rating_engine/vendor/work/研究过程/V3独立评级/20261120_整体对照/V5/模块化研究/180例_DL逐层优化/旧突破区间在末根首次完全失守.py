from 旧报价突破后穿过整段高低再失守 import compare
from 基于固定入口的独立选点评分 import test_points


def choose(bars,t,s,coords):
    _,events=compare(bars,t,s,coords)
    # Orient to the earlier impulse.
    side='long' if s=='short' else 'short'
    sign=1 if side=='long' else -1;lo='Low' if sign==1 else 'High'
    l=[sign*b[lo] for b in bars];c=[sign*b['Close'] for b in bars]
    arms={a:(t,s) for a in ('below_origin','new_close','first_close','new_close_first')}
    for a in arms:
        hits=[]
        for e in events:
            i=e['i']
            below=c[t]<l[i];fresh=c[t]<min(l[i:t])
            first=min(c[i:t])>=l[i]
            if below and (a not in ('new_close','new_close_first') or fresh) and (a not in ('first_close','new_close_first') or first):hits.append(i)
        if hits:arms[a]=(min(hits),side)
    return arms,events
if __name__=='__main__':test_points('旧区间双侧扫过完整180例.json','末收线相对旧突破起点的失守',choose)
