"""Draw entirely new charts using disagreements with the stored terminal judgement."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys

from 历史已收时段抽样 import HERE, ROOT, exclusions
from 多切点整理归属 import datasets,fit,probes
from 多切点全训练校准 import probability
from 两次独立成交区的分界 import matrix
from 窗口对照输入 import source_rows
from scripts.v3_benchmark.modular_v5.contracts import Context,digest

OUT=HERE/"原自动终判分歧新图"


def inputs(skip):
    raise RuntimeError("此研究入口未随评级运行时迁入")


def main():
    exact,*_=datasets()
    books={r["id"]:r["chart"] for r in source_rows()}
    support=[matrix(r,books) for r in exact]
    prior=fit(support,"multiple_cuts")
    alternative=fit([r|dict(matrix=r["both"]) for r in support],"multiple_cuts")
    hold=exclusions()
    grid=defaultdict(list)
    counts=Counter()
    for market,symbol,ctx,full,old,t,d,h in inputs(hold):
        grade=old["grades"]["dl"]
        counts[market+"/"+grade+"/available"]+=1
        u=probes(ctx,(t,d))
        if u is None:
            continue
        a,_=probability(prior,u)
        if .36<a<.64 or (a>=.64 and grade=="S") or (a<=.36 and grade=="C"):
            continue
        f=matrix(dict(id=h,point=(t,d),**u),{h:ctx})["both"]
        b,_=probability(alternative,u|dict(matrix=f))
        short=(grade=="S" and max(a,b)<=.36)
        long=(grade=="C" and min(a,b)>=.64)
        if short or long:
            arm="short_family" if short else "long_family"
            counts[market+"/"+arm+"/possible"]+=1
            margin=(.5-max(a,b)) if short else (min(a,b)-.5)
            grid[market,arm].append((margin,h,market,symbol,ctx,full,t,d,u["q"]+89,grade,(a,b)))
    chosen=[]
    separate={}
    used=set()
    for key,bundle in sorted(grid.items()):
        periods=set()
        # Examine both strongest dissent and a different price pattern with
        # the same dissent. Do not filter after reading frozen bare charts.
        for k, x in enumerate(sorted(bundle,key=lambda v:(-v[0],v[1]))):
            margin,h,m,s,c,full,t,d,stop,grade,scores=x
            day=c["cutoff"][:10]
            if (m,s) in used or day in periods:
                continue
            used.add((m,s))
            periods.add(day)
            chosen.append(dict(market=m,symbol=s,at=t,side=d,end=stop,
                               prefix=dict(dataset=c,sha256=h)))
            separate[h]=dict(raw=full,sha=digest(full),prior_dl=grade,structural_votes=scores,arm=key)
            if len(periods)==4:
                break
    print(dict(counts),"sample",len(chosen),flush=True)
    if not chosen:
        return
    OUT.mkdir(exist_ok=True)
    (OUT/"单品种裸图").mkdir(exist_ok=True)
    visible=OUT/"行情输入.json"
    original=OUT/"带全截止自动原行情.json"
    for f,v in ((visible,chosen),(original,separate)):
        with f.open("x") as h:
            json.dump(v,h,ensure_ascii=False,allow_nan=False)
    with (OUT/"抽样冻结.json").open("x") as f:
        json.dump(dict(n=len(chosen),dest=sha256(visible.read_bytes()).hexdigest(),
                 original=sha256(original.read_bytes()).hexdigest(),sketch_counts=counts,
                 recipe=sha256(Path(__file__).read_bytes()).hexdigest()),f,ensure_ascii=False,indent=2)
    auto_draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    auto_draw.__globals__["OUT"]=OUT
    for r in chosen:
        print(auto_draw(r),r["side"],r["at"]+1,r["end"]-88,r["prefix"]["dataset"]["cutoff"],flush=True)


if __name__=="__main__":
    main()
