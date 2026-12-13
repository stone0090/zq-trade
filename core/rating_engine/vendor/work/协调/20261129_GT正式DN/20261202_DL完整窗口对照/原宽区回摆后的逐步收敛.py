"""Locate a paid outer range with a subsequent honest contraction on the launch side."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np

from 本轮已验DL基线 import accepted,result
from 四窗同起价持续回访候选 import visits
from 回访之间有独立实体换区 import proposed
from 旧突破候选回归验收 import write
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent


def case(chart,point):
    recurring=visits(chart,point)
    if recurring is None:
        return None
    q,end=recurring["q"],recurring["end"]
    if q<42 or recurring["last_gap"]>15:
        return None
    a,d=point[:2]
    bars=chart["bars"][:a+1]
    sign=1 if d=="long" else -1
    old=recurring["center"]
    u=recurring["typical"]
    frame=np.array([[r[k] for k in ("Open","Close","High","Low")] for r in bars[:end+1]])
    o,c,h,l=frame.T
    body,closes,low,high=(np.round(sign*(p-old)/u,9) for p in ((o+c)/2,c,l if sign==1 else h,
                                                               h if sign==1 else l))
    base=(q-40,q+11)
    middle=(q+11,end-30)
    final=(end-30,end+1)
    limits=[]
    distances=[]
    for width in (32,40):
        a,b=base
        a=q-width
        j,k=middle
        x,y=final
        t1=body[a:b]
        t2=body[j:k]
        tail=body[x:y]
        if min(len(t1),len(t2),len(tail))<20:
            return None
        begin=np.quantile(t1,(.10,.5,.90))
        largest=np.quantile(t2,(.10,.5,.90))
        finish=np.quantile(tail,(.10,.5,.90))
        if not (begin[2]-begin[0]>5 and largest[2]-largest[0]>5 and
                abs(begin[0]-largest[0])<=2 and abs(begin[2]-largest[2])<=2.5):
            return None
        if abs(begin[1]-largest[1])>max(2.5,(begin[2]-begin[0])/2):
            return None
        # Require real traded lows at both locations and a separately completed
        # retreat; a lower wick by itself provides no maturity.
        touched=[]
        for lo,hi,p in ((a,b,begin),(j,k,largest)):
            near=(low[lo:hi]<=p[0]+1)&(body[lo:hi]<=p[0]+1)&(closes[lo:hi]<=p[0]+1)
            entered=np.flatnonzero(near)+lo
            risen=[int(z) for z in entered if np.max(closes[z:min(z+12,hi)])>=p[1]]
            if not risen:
                return None
            touched.append(risen)
        shell=[min(begin[0],largest[0]),max(begin[2],largest[2])]
        inset=min(finish[0]-shell[0],shell[1]-finish[2])
        if inset<1 or finish[2]-finish[0]>.67*min(begin[2]-begin[0],largest[2]-largest[0]):
            return None
        real_inside=(min(tail)>=shell[0]-1.5 and max(tail)<=shell[1]+1.5 and
                     min(closes[x:y])>=shell[0]-1.5 and max(closes[x:y])<=shell[1]+1.5)
        if not real_inside:
            return None
        limits.append(dict(early=[float(v*u*sign+old) for v in begin],
                           middle=[float(v*u*sign+old) for v in largest],
                           late=[float(v*u*sign+old) for v in finish],returns=touched))
    return dict(q=q,end=end,near=recurring,measured=limits)


def precheck():
    rows,old=accepted("development")
    samples=[dict(chart=r["dataset"],point=result(old[r["id"]])[:3],
                   symbol=r["dataset"]["symbol"],grade=result(old[r["id"]])[-1],
                   scope="development") for r in rows if result(old[r["id"]])[-1]=="C"]
    samples.extend(proposed())
    seen=defaultdict(Counter)
    nominees=[]
    for item in samples:
        c=item["chart"]
        p=item["point"]
        if p[0]<96:
            continue
        got=case(c,p)
        m=seen[item["scope"]]
        m.update(n=1,selected=bool(got))
        if not got:
            continue
        m[item["grade"]]+=1
        nominees.append(dict(symbol=item["symbol"],scope=item["scope"],ds=p,truth=item["grade"],proof=got))
        print(item["scope"],item["symbol"],item["grade"],got["measured"],flush=True)
    write(HERE/"宽区回摆收敛预检.json",dict(scopes=seen,results=nominees,code=sha256(Path(__file__).read_bytes()).hexdigest()))
    print({r:dict(m) for r,m in seen.items()},flush=True)


if __name__=="__main__":
    precheck()
