"""Freeze historical occurrences of a real detached phase and unbounded DL scopes."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import runpy

from 备用窗到行情首根的独立补图 import OUT as ACTIVE, shape, native
from 历史已收时段抽样 import ROOT, ZONES, ZoneInfo, datetime, freeze, local, prospects
from 同次首收另源行情抽样 import previous_symbols
from 旧突破候选回归验收 import read, write
from v3_entry_benchmark import features

HERE = Path(__file__).resolve().parent
OUT = HERE / "同段真实断层与备用窗首根结合核验"


def run(item):
    m,s,path,source,ends,options=item
    raw=source["payload"]["frame"]
    bars=[dict(zip(raw["columns"],r,strict=True)) for r in raw["data"]]
    shapes={}
    totals=Counter()
    for t,d,day,_,_ in options:
        chunk=bars[t-299:t+1]
        totals["cuts"]+=1
        check=shape(dict(bars=chunk),(299,d))
        if not check:
            continue
        totals["shape"]+=1
        computed, anchors=features(chunk,d,None)
        lengths=[computed[f"w{k}_count"] for k in (32,64,96)]
        if not (0 in anchors and all(x==299 or x<90 for x in lengths)):
            continue
        totals["unbounded"]+=1
        token=sha256(f"scope-left-move-v1/{s}/{ends[t]}".encode()).hexdigest()
        if d not in shapes or token<shapes[d][0]:
            shapes[d]=token,day,m,s,path,t,d
    return totals,shapes


def main():
    used=previous_symbols()
    for p in HERE.glob("*/行情输入.json"):
        visible=read(p)
        if isinstance(visible,list):
            used.update((r["market"],r["symbol"].upper()) for r in visible if isinstance(r,dict)
                        and r.get("market") and r.get("symbol"))
    totals=Counter()
    inputs=[]
    for m,s,path,source,ends in local():
        if (m,s) in used:
            continue
        options=list(prospects(source["payload"],ends))
        if options:
            inputs.append((m,s,path,source,ends,options))
    queue=defaultdict(list)
    with ProcessPoolExecutor(6,mp_context=get_context("spawn")) as pool:
        for i,(count,found) in enumerate(pool.map(run,inputs,chunksize=3),1):
            totals.update(count)
            for d,shape_ in found.items():
                queue[shape_[2],d].append(shape_)
            if i%140==0:
                print("historical symbols",i,"/",len(inputs),dict(totals),flush=True)
    chosen=[]
    for key,records in sorted(queue.items()):
        dates=set()
        for token,day,m,s,path,t,d in sorted(records):
            if (m,s) in used or day[:7] in dates:
                continue
            raw=read(path)
            try:
                ends=[datetime.fromisoformat(z).astimezone(ZoneInfo(ZONES[m])).isoformat()
                      for z in raw["payload"]["attrs"]["closed_bar_times"]]
                public,source=freeze(raw,t,d,m,s,ends)
            except (ValueError,OSError,AssertionError):
                continue
            c=public["prefix"]["dataset"]
            h=public["prefix"]["sha256"]
            chosen.append(dict(market=m,symbol=s,chart=c,prefix=c,stamp=h,source=h,
                               point=(299,d,h),lineage=source,ordering=token))
            used.add((m,s))
            dates.add(day[:7])
            if len(dates)==4:
                break
    OUT.mkdir(exist_ok=True)
    write(OUT/"完整原行情预选.json",dict(counters=totals,groups={"/".join(k):len(v) for k,v in queue.items()},
          selected=chosen,code=sha256(Path(__file__).read_bytes()).hexdigest()))
    print("geometry",dict(totals),"frozen",len(chosen),flush=True)
    if not chosen:
        return
    with ProcessPoolExecutor(min(5,len(chosen)),mp_context=get_context("spawn")) as pool:
        values=list(pool.map(native,chosen))
    checks=[r|v for r,v in zip(chosen,values,strict=True) if v is not None]
    write(OUT/"真实输入读值与样本账.json",dict(charts=checks))
    with_conflict=[r for r in checks if r["unbounded"]]
    without_conflict=[r for r in checks if not r["unbounded"]]
    selected=with_conflict+sorted(without_conflict,key=lambda r:r["stamp"])[:4]
    (OUT/"单品种裸图").mkdir(exist_ok=True)
    views=[]
    for r in selected:
        p=r["point"]
        views.append(dict(market=r["market"],symbol=r["symbol"],at=p[0],side=p[1],
                          end=r["geometry"][0],prefix=dict(dataset=r["prefix"],sha256=p[2])))
    write(OUT/"行情输入.json",views)
    draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    draw.__globals__["OUT"]=OUT
    for r in views:
        print(draw(r),r["market"],r["prefix"]["dataset"]["cutoff"],flush=True)
    print("exact unbounded scopes",len(with_conflict),"blind charts",len(views),flush=True)


if __name__=="__main__":
    main()
