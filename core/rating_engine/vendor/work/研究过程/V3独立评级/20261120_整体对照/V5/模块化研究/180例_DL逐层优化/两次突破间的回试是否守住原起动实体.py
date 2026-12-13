from 基于固定入口的独立选点评分 import test_points


def choose(bars,t,s,coords):
    sign=1 if s=='long' else -1
    hi,lo=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=([sign*b[k] for b in bars] for k in ('Open',hi,lo,'Close'))
    arms={a:(t,s) for a in ('held_body','tested_open','tested_low','original_cross')}
    menu=[]
    if t<90 or not o[t]<=max(h[t-90:t])<c[t]:return arms,menu
    for i,side,p,*_ in coords:
        if s!=side or not max(90,t-89)<=i<t-1:continue
        edge=max(h[i-90:i])
        if not o[i]<=edge<c[i] or min(c[i+1:t])<o[i] or min(c[i+1:t])>=edge:continue
        if max(h[i:t])<=edge:continue
        lowest=min(l[i+1:t]);menu.append(dict(i=i,open=lowest<=o[i],low=lowest<=l[i],prior=o[i]<=sign*p<c[i]))
    for a in arms:
        hits=[e['i'] for e in menu if (a=='held_body' or e['open']) and (a not in ('tested_low','original_cross') or e['low']) and (a!='original_cross' or e['prior'])]
        if hits:arms[a]=(min(hits),s)
    return arms,menu
if __name__=='__main__':test_points('旧区间双侧扫过完整180例.json','两次穿越整段外沿间真实回试',choose)
