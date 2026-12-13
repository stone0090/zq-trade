from 基于固定入口的独立选点评分 import test_points


def choose(bars,t,s,coords):
    sign=1 if s=='long' else -1;hi,lo=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=([sign*b[k] for b in bars] for k in ('Open',hi,lo,'Close'))
    last=len(bars)-1;prices={i:sign*p for i,side,p,*_ in coords if side==s}
    arms={a:(t,s) for a in ('enclosed','outside','latest_test','new_quote')}
    if last not in prices or t not in prices or last<=t+2:return arms,{}
    mother=t+1;old,new=prices[t],prices[last]
    enclosed=min(l[mother+1:])>=l[mother] and max(h[mother+1:])<=h[mother]
    outside=o[t]<=old<c[t] and c[mother]>old and l[mother]<old<h[mother]
    test=l[last]<=new<=h[last] and c[last]<new
    for a in arms:
        if enclosed and (a=='enclosed' or outside) and (a not in ('latest_test','new_quote') or test) and (a!='new_quote' or new>old):
            arms[a]=(last,s)
    return arms,dict(enclosed=enclosed,outside=outside,test=test,new=new,old=old)
if __name__=='__main__':test_points('双次突破间回测原低点完整180例.json','突破后跟随柱内继续整理',choose)
