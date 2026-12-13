"""Sample independent cached timestamps that meet the frozen contraction evidence."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

from 历史已收时段抽样 import local,prospects,freeze,datetime,ZoneInfo,ZONES
from 历史自动终判队列 import RAW
from 历史终判市场方向补足 import EXTRA
from 历史旧价回返独立抽样 import RAW_CUTS
from 历史首破选点补证抽样 import RECORD
from 原宽区回摆后的逐步收敛 import case
from 旧突破候选回归验收 import read,write

OUT=Path(__file__).resolve().parent/"历史足长后收敛"
QUEUE=OUT/"完整行情提名冻结.json"


def find(r):
    m,s,path,src,ends=r
    frame=src["payload"]["frame"]
    columns=frame["columns"]
    b=[dict(zip(columns,x,strict=True)) for x in frame["data"]]
    ct=Counter()
    out={}
    for a,d,day,regime,distance in prospects(src["payload"],ends):
        ct["scanned"]+=1
        area=dict(bars=b[a-299:a+1])
        shape=case(area,(299,d))
        if not shape:
            continue
        ct[f"{m}/{d}/shape"]+=1
        stamp=sha256(f"old-contraction-v1/{m}/{s}/{ends[a]}".encode()).hexdigest()
        if d not in out or stamp<out[d][0]:
            out[d]=(stamp,a,day,path,m,s,d)
    return ct,list(out.values())


def main():
    used={(r["market"],r["symbol"]) for f,k in ((RAW,"records"),(EXTRA,"records"),
          (RAW_CUTS,"rows"),(RECORD,"rows")) for r in read(f)[k]}
    queue=[(m,s,p,src,ends) for m,s,p,src,ends in local() if (m,s) not in used]
    picks=[]
    scores=Counter()
    with ProcessPoolExecutor(7,mp_context=get_context("spawn")) as p:
        for i,(count,results) in enumerate(p.map(find,queue,chunksize=4),1):
            picks.extend(results)
            scores.update(count)
            if i%150==0:
                print("historical congestion source lookup",i,"/",len(queue),dict(scores),flush=True)
    quotas=Counter()
    periods=Counter()
    kept=[]
    for token,a,day,path,m,s,d in sorted(picks):
        if (m,s) in used or periods[m,d,day[:7]]>=1 or quotas[m,d]>=5:
            continue
        source=read(path)
        ends=[datetime.fromisoformat(t).astimezone(ZoneInfo(ZONES[m])).isoformat()
              for t in source["payload"]["attrs"]["closed_bar_times"]]
        try:
            r,lineage=freeze(source,a,d,m,s,ends)
        except (ValueError,AssertionError,OSError):
            continue
        kept.append(dict(r,lineage=lineage,sampling_digest=token))
        quotas[m,d]+=1
        periods[m,d,day[:7]]+=1
        used.add((m,s))
    OUT.mkdir(exist_ok=True)
    write(QUEUE,dict(rows=kept,n=len(kept),stats=scores,code=sha256(Path(__file__).read_bytes()).hexdigest()))
    print(dict(scores),"kept",[(r["market"],r["symbol"],r["side"]) for r in kept],flush=True)


if __name__=="__main__":
    main()
