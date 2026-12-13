"""Sample old independent hours then freeze the actual automatic coordinates for review."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import runpy
import sys

from 历史已收时段抽样 import ROOT,local,freeze,prospects
from 本轮已验DL基线 import automatic,result
from 多切点真实自动候选 import upstream
from 多切点整理归属 import datasets,fit,probes
from 多切点全训练校准 import probability
from 两次独立成交区的分界 import matrix
from 窗口对照输入 import source_rows
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE=Path(__file__).resolve().parent
OUT=HERE/"历史自动终判原图"
RAW=OUT/"来源选取冻结.json"
REPLAY=OUT/"完整行情与机器输出.json"
MANUAL=OUT/"行情输入.json"


def enrollment():
    queue=defaultdict(list)
    counter=Counter()
    for market,symbol,path,source,ends in local():
        arms={}
        for at,side,day,regime,distance in prospects(source["payload"],ends):
            mark=sha256(f"historical-terminal-v1/{market}/{symbol}/{ends[at]}".encode()).hexdigest()
            key=(market,side,regime)
            if key not in arms or mark<arms[key][0]:
                arms[key]=(mark,at,day)
        for key,(mark,at,day) in arms.items():
            queue[key].append((mark,at,day,symbol,path))
        counter[market]+=1
    return counter,queue


def prepare():
    observed,pools=enrollment()
    (OUT/"单品种裸图").mkdir(exist_ok=True,parents=True)
    used=set()
    periods=Counter()
    chosen=[]
    for arm,rows in sorted(pools.items()):
        m,d,regime=arm
        kept=0
        for token,at,day,symbol,p in sorted(rows):
            period=day[:7]
            if (m,symbol) in used or periods[m,period]>=5 or periods[m,day]>=2:
                continue
            src=read(p)
            from 历史已收时段抽样 import datetime,ZoneInfo,ZONES
            ends=[datetime.fromisoformat(x).astimezone(ZoneInfo(ZONES[m])).isoformat()
                  for x in src["payload"]["attrs"]["closed_bar_times"]]
            try:
                item,ledger=freeze(src,at,d,m,symbol,ends)
            except (AssertionError,ValueError,OSError):
                continue
            chosen.append(dict(item,receipt=ledger,sampling=dict(arm=arm,day=day,digest=token)))
            used.add((m,symbol))
            periods[m,period]+=1
            periods[m,day]+=1
            kept+=1
            if kept>= (3 if m=="hk" else 7):
                break
    write(RAW,dict(records=chosen,seen=dict(observed),requested_arms={"/".join(k):len(v) for k,v in pools.items()}))
    print("frozen source histories",len(chosen),dict(Counter("/".join(r["sampling"]["arm"]) for r in chosen)),flush=True)


def cold(item):
    chart=item["prefix"]["dataset"]
    upstream.cold.__globals__["weights"]()
    source,outcome=automatic(chart)
    assert source==item["prefix"]["sha256"]==digest(chart)
    return plain(dict(outcome=outcome,source=source,auto=result(outcome)))


def run():
    q=read(RAW)["records"]
    reviews=[]
    with ProcessPoolExecutor(7,mp_context=get_context("spawn")) as pool:
        for i,(row,actual) in enumerate(zip(q,pool.map(cold,q,chunksize=1),strict=True),1):
            reviews.append(dict(market=row["market"],symbol=row["symbol"],**actual))
            if i%6==0:
                print("true historical automatic replay",i,"/",len(q),flush=True)
    assert len(reviews)==len(q)
    write(REPLAY,dict(raw=sha256(RAW.read_bytes()).hexdigest(),scored=reviews))


def shortlist():
    audit=read(REPLAY)
    assert audit["raw"]==sha256(RAW.read_bytes()).hexdigest()
    raw={r["prefix"]["sha256"]:r for r in read(RAW)["records"]}
    exact,*_=datasets()
    visible={r["id"]:r["chart"] for r in source_rows()}
    facts=[matrix(r,visible) for r in exact]
    old=fit(facts,"multiple_cuts")
    alt=fit([r|dict(matrix=r["both"]) for r in facts],"multiple_cuts")
    membership=defaultdict(list)
    ledger=[]
    for case in audit["scored"]:
        a,d,h,g=case["auto"]
        if g not in ("S","C") or d not in ("long","short") or a<145:
            continue
        review=raw[case["source"]]
        ds=Context.freeze(review["prefix"]["dataset"],a,d).dataset
        assert h==digest(ds)
        record=probes(ds,(a,d))
        if record is None:
            continue
        one,_=probability(old,record)
        second_matrix=matrix(dict(id=h,point=(a,d),**record),{h:ds})["both"]
        two,_=probability(alt,record|dict(matrix=second_matrix))
        row=dict(market=case["market"],symbol=case["symbol"],at=a,side=d,
                 end=record["q"]+89,prefix=dict(dataset=ds,sha256=h))
        q=(1. if g=="C" else 0.)
        signed=min(one,two) if q else 1-max(one,two)
        track=(row["market"],"long_disagreement" if g=="C" else "short_disagreement")
        mark=review["sampling"]["digest"]
        review_meta=dict(source=case["source"],votes=(one,two),disagreement=signed,prior=g,
                         historical_period=ds["cutoff"][:7],sample_score=mark)
        ledger.append(dict(point=h,**review_meta))
        membership[track].append((signed,mark,row,review_meta))
    chosen=[]
    used=set()
    blocks=Counter()
    for k,values in sorted(membership.items()):
        for r in sorted(values,key=lambda x:(-x[0],x[1])):
            s,t,row,m=r
            identity=(row["market"],row["symbol"])
            if s<.42 or identity in used or blocks[k]>=3:
                continue
            chosen.append(row)
            used.add(identity)
            blocks[k]+=1
    # Comparison shots are picked independently, including agreement examples.
    ordinary=Counter()
    for k,values in sorted(membership.items()):
        for score,mark,row,meta in sorted(values,key=lambda r:r[1]):
            identity=(row["market"],row["symbol"])
            if identity in used or ordinary[k]>=2:
                continue
            chosen.append(row)
            used.add(identity)
            ordinary[k]+=1
    ordered=sorted(chosen,key=lambda r:(r["market"],r["symbol"]))
    write(MANUAL,ordered)
    write(OUT/"研究与人工分开索引.json",dict(input=sha256(MANUAL.read_bytes()).hexdigest(),
          raw=sha256(RAW.read_bytes()).hexdigest(),automatic=sha256(REPLAY.read_bytes()).hexdigest(),
          recipe=sha256(Path(__file__).read_bytes()).hexdigest(),
          design_selection=[r for r in ledger if r["point"] in {q["prefix"]["sha256"] for q in ordered}],
          groups={"/".join(k):len(v) for k,v in membership.items()},
          eligible=len(ledger),n=len(ordered)))
    d=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    d.__globals__["OUT"]=OUT
    for r in ordered:
        print(d(r),r["side"],r["at"]+1,r["end"]-88,r["prefix"]["dataset"]["cutoff"],flush=True)


if __name__=="__main__":
    {"prepare":prepare,"run":run,"shortlist":shortlist}[sys.argv[1]]()
