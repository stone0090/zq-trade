"""Assess market-only boundary witnesses against the protected GT and instrument inputs."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent / "20261204_品种库DL复核"
sys.path.insert(0,str(AUDIT))
from 复核 import inspect, initialize, read, RELEASE


def gaps(bars, end):
    o,h,l,c = np.array([[b[k] for k in ("Open","High","Low","Close")] for b in bars]).T
    midpoint=(o+c)*.5
    prev=np.r_[c[0],c[:-1]]
    tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    notes=[]
    for j in range(max(64,end-90),end-11):
        unit=float(np.median(tr[j-32:j]))
        if unit<=0:
            continue
        for s,far,near in ((1,h,l),(-1,-l,-h)):
            if near[j]-far[j-1] < 1.5*unit:
                continue
            old=np.median(s*midpoint[j-32:j])
            latest=np.median(s*midpoint[end-11:end+1])
            if latest-old < 4*unit or min(s*midpoint[j:end+1]) <= old + unit:
                continue
            following=s*midpoint[j:j+5]
            if max(following)-min(following)<unit:
                continue
            continuation = min(s*(c[j+1]-o[j+1]), s*(c[j+1]-c[j])) >= unit
            notes.append(dict(start=j+1+int(continuation),gap_at=j,unit=unit,
                              distance=float((latest-old)/unit)))
    return notes


def facts(row):
    r=inspect(row)
    ds=row["snapshot"]["dataset"]
    r["gaps"]=gaps(ds["bars"][:r["at"]+1], r["end"])
    return r


def inputs(role):
    from 本轮已验DL基线 import accepted
    rows, _ = accepted(role)
    jobs=[]
    for row in rows:
        receipt=read(RELEASE/"gt-replays"/f'{row["id"]}.json')["output"]
        assert receipt["input_sha"]==row["input_sha"]
        if receipt["prediction"]["grades"]["dl"]=="S":
            d=row["dataset"]
            jobs.append(dict(id=row["id"],market=d["market"],symbol=d["symbol"],symbol_name=d["symbol"],
                             snapshot=dict(dataset=d,sha256=row["input_sha"]),rating=receipt))
    return jobs


if __name__=="__main__":
    initialize()
    role=sys.argv[1]
    jobs=read(AUDIT/"冻结快照.json")["rows"] if role=="market" else inputs(role)
    with ProcessPoolExecutor(6,mp_context=get_context("spawn"),initializer=initialize) as pool:
        data=list(pool.map(facts,jobs,chunksize=3))
    print(json.dumps(data,ensure_ascii=False,indent=2),flush=True)
