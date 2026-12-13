"""Freeze independent historical continuations before deciding the actual launch clock."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import runpy

import numpy as np

from 历史已收时段抽样 import local,freeze,ROOT,datetime,ZoneInfo,ZONES
from 历史自动终判队列 import RAW
from 历史终判市场方向补足 import EXTRA
from 历史旧价回返独立抽样 import RAW_CUTS
from 旧突破候选回归验收 import read,write

HERE=Path(__file__).resolve().parent
OUT=HERE/"历史真实首破裸图"
RECORD=OUT/"完整行情冻结.json"


def events(src,ends):
    data=src["payload"]["frame"]
    columns={k:i for i,k in enumerate(data["columns"])}
    raw=np.asarray(data["data"],dtype=float)
    if not np.isfinite(raw).all():
        return
    o,h,l,c=(raw[:,columns[k]] for k in ("Open","High","Low","Close"))
    for sign in (1,-1):
        body=sign*(c-o)
        highs,lows=(h,l) if sign==1 else (-l,-h)
        opening,closing=sign*o,sign*c
        for a in range(299,len(c)-25,2):
            u=float(np.median((h-l)[a-96:a]))
            if not u>0 or body[a]<1.0*u:
                continue
            horizon=highs[a-90:a]
            edge=float(max(horizon))
            if closing[a]<edge+.3*u or opening[a]>edge or closing[a-1]>edge-.25*u:
                continue
            if edge-np.quantile(horizon,.85)>2*u:
                continue
            high=(horizon>=edge-u)
            hits=np.flatnonzero(high)
            if len(hits)<4 or hits[-1]-hits[0]<15:
                continue
            reach=closing[a+1:a+10]
            before=float(opening[a])
            last=a+int(np.argmax(np.abs(body[a+3:a+11])))+3
            if len(reach)<8:
                continue
            if body[last]>body[a] and np.all(lows[a+1:last+1]>before):
                shape="later_same"
            elif np.any(reach<before-u) and body[last]<-1.2*u:
                shape="opposite"
            elif reach[-1]>edge and np.any(reach<edge) and body[last]>0:
                shape="retest_same"
            elif reach[-1]>edge and min(reach)>edge:
                shape="holds"
            else:
                continue
            day=ends[last][:10]
            # Selection only. Human review sees the unmarked complete prefix,
            # including several later candles but no proposed clock.
            token=sha256(f"history-entry-v1/{sign}/{ends[last]}/{a}".encode()).hexdigest()
            side="long" if sign==1 else "short"
            yield dict(token=token,shape=shape,start=a,cutoff=last,side=side,day=day,
                       edge=sign*edge,typical=u)


def collect():
    skip={(k["market"],k["symbol"]) for p,key in ((RAW,"records"),(EXTRA,"records"),(RAW_CUTS,"rows"))
          for k in read(p)[key]}
    candidates=defaultdict(list)
    counts=Counter()
    for m,s,p,data,ends in local():
        if (m,s) in skip:
            continue
        found={}
        for item in events(data,ends):
            k=m,item["side"],item["shape"]
            if k not in found or item["token"]<found[k]["token"]:
                found[k]=item
        for k,q in found.items():
            candidates[k].append((q["token"],s,p,q))
            counts[m+"/"+q["side"]+"/"+q["shape"]]+=1
    chosen=[]
    used=set()
    counts_by_month=Counter()
    for group,bundle in sorted(candidates.items()):
        m,d,shape=group
        n=0
        limit=2 if shape in ("later_same","retest_same","opposite") else 1
        for token,s,p,i in sorted(bundle):
            month=i["day"][:7]
            if (m,s) in used or counts_by_month[m,d,shape,month]:
                continue
            latest=read(p)
            ends=[datetime.fromisoformat(t).astimezone(ZoneInfo(ZONES[m])).isoformat()
                  for t in latest["payload"]["attrs"]["closed_bar_times"]]
            try:
                row,source=freeze(latest,i["cutoff"],d,m,s,ends)
            except (ValueError,AssertionError,OSError):
                continue
            chosen.append(dict(row,source=source,mechanical_screen=i))
            used.add((m,s))
            counts_by_month[m,d,shape,month]+=1
            n+=1
            if n>=limit:
                break
    (OUT/"单品种裸图").mkdir(exist_ok=True,parents=True)
    public=[{k:r[k] for k in ("market","symbol","prefix","at","end","side")} for r in chosen]
    blinded=OUT/"行情输入.json"
    write(blinded,public)
    write(RECORD,dict(rows=chosen,counts=counts,input=sha256(blinded.read_bytes()).hexdigest(),
                     method=sha256(Path(__file__).read_bytes()).hexdigest()))
    draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    draw.__globals__["OUT"]=OUT
    for r in public:
        print(draw(r),r["market"],r["prefix"]["dataset"]["cutoff"],flush=True)
    print("available",dict(counts),"drawn",len(public),flush=True)


if __name__=="__main__":
    collect()
