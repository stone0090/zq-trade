from 核验自动DL import HERE,read,save
from 旧区间双侧穿越与随后跳离的候选排序 import test
# Direction reversals need a separate coordinate, so mirror the reference-neutral
# integer-index result onto the opposite side only on genuinely changed points.
from 固定候选中完整突破与冻结末端的对照 import events


def compare(bars,t,side,coords):
    s='short' if side=='long' else 'long';sign=1 if s=='long' else -1
    hi,lo=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=([sign*b[k] for b in bars] for k in ('Open',hi,lo,'Close'))
    current=next((q for q in coords if q[:2]==[t,side]),None)
    opts={a:(t,side) for a in ('full','all_inside','failed_origin','fresh_extreme')}
    if t!=len(bars)-1 or not current or l[t]<=sign*current[2]:return opts,[]
    menu=[]
    for i,d,p,*_ in coords:
        if d!=s or not max(90,t-90)<=i<t:continue
        q=sign*p;edge=max(h[i-90:i])
        if not o[i]<=q<c[i]<=edge or not c[t]<q:continue
        j=i+1
        while j<=t and c[j]>=q:j+=1
        if j<=i+1 or max(c[i:j])<=edge:continue
        menu.append(dict(i=i,end=j,inside=max(h[j:t+1])<edge,origin=c[t]<l[i],fresh=h[t]<l[i]))
    for a in opts:
        hits=[e['i'] for e in menu if (a=='full' or e['inside']) and (a not in ('failed_origin','fresh_extreme') or e['origin']) and (a!='fresh_extreme' or e['fresh'])]
        if hits:opts[a]=(min(hits),s)
    return opts,menu

if __name__=='__main__':
    from 基于固定入口的独立选点评分 import test_points
    test_points('旧区间双侧扫过完整180例.json','早次穿过报价与整段外沿的退回',compare)
