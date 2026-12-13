"""Freeze historical cached OHLC independent of latest-chart and GT rosters."""
from core.data.quote_digest import digest as cache_digest
from core.rating_engine.paths import REPO_ROOT
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import sqlite3
from zoneinfo import ZoneInfo

import numpy as np

from 整理归属新图备选 import HERE,ROOT
from 跨九十根对照抽样 import exclude_previous
from scripts.v3_benchmark.modular_v5.contracts import digest
from v3_entry_events import measure_entry

REPO=REPO_ROOT
CACHE=REPO/"data/normal_quote_cache"
OUT=HERE/"历史已收成交分段"
ZONES={"cn":"Asia/Shanghai","us":"America/New_York","hk":"Asia/Hong_Kong"}
HEADER = re.compile(rb'"symbol"\s*:\s*"([A-Za-z0-9.^=-]+)"')


def exclusions():
    ops=runpy.run_path(str(ROOT/"上线.py"))
    with closing(sqlite3.connect((REPO/"data/zqtrade.db").as_uri()+"?mode=ro",uri=True)) as database:
        out=exclude_previous(ops,database)
    for folder in (HERE,*ROOT.glob("20261201_DL*")):
        for path in (*folder.glob("*/行情输入.json"),*folder.glob("*裸图输入.json")):
            raw=json.loads(path.read_text())
            if isinstance(raw,list):
                out.update((r["market"],str(r["symbol"]).upper()) for r in raw if "market" in r and "symbol" in r)
    return out


def local():
    blocked=exclusions()
    for market in ZONES:
        for path in sorted(CACHE.glob(market+"_*.json")):
            with path.open("rb") as f:
                symbol=HEADER.search(f.read(512))
            if symbol is None:
                continue
            sym=symbol.group(1).decode().upper()
            if (market,sym) in blocked:
                continue
            original=json.loads(path.read_bytes())
            raw=original["payload"]
            m=raw["metadata"]
            if (raw["market"],raw["symbol"].upper()) != (market,sym) or m.get("period")!="1h":
                continue
            ends=raw["attrs"].get("closed_bar_times")
            if not isinstance(ends,list) or len(ends)!=len(raw["frame"]["data"]) or len(ends)<400:
                continue
            yield market,sym,path,original,[datetime.fromisoformat(t).astimezone(ZoneInfo(ZONES[market])).isoformat() for t in ends]


def prospects(raw, ends):
    frame=raw["frame"]
    oo,hi,lo,cc=[frame["columns"].index(k) for k in ("Open","High","Low","Close")]
    arr=np.array(frame["data"],dtype=float)
    if not np.isfinite(arr).all() or np.any(arr[:,lo]<=0):
        return
    for at in range(299,len(arr)-100):
        if at%3:
            continue
        first=max(0,at-120)
        unit=float(np.median(arr[first:at,hi]-arr[first:at,lo]))
        sign=1 if arr[at,cc]>=arr[at,oo] else -1
        z=arr[:at+1,hi] if sign==1 else -arr[:at+1,lo]
        close=sign*arr[at,cc]
        if unit<=0 or sign*(arr[at,cc]-arr[at,oo]) < unit or close<=np.quantile(z[-25:-1], .85):
            continue
        mid=sign*(arr[:,oo]+arr[:,cc])/2
        old=mid[at-120:at-88]
        new=mid[at-50:at-2]
        old_q=np.quantile(old,(.20,.80))
        new_q=np.quantile(new,(.20,.80))
        distance=max(old_q[0]-new_q[1],new_q[0]-old_q[1])/unit
        side_at_90=mid[at-93:at-86]
        if abs(float(np.median(side_at_90))-float(np.median(new)))/unit>25:
            continue
        day=ends[at][:10]
        structural_regime="separated" if distance>0 else "overlap"
        yield at,"long" if sign==1 else "short",day,structural_regime,float(distance)


def freeze(src, at, side, market, sym, ends):
    origin=src["payload"]
    assert cache_digest(origin)==src["sha256"]
    proof=origin["metadata"]["source_receipt"]
    root=Path(proof["directory"])
    assert json.loads((root/"receipt.json").read_text())==proof
    assert sha256((root/"response.body").read_bytes()).hexdigest()==proof["response_sha256"]
    frame=origin["frame"]
    cols=frame["columns"]
    start=at-299
    times=[datetime.fromisoformat(x) for x in ends[start:at+1]]
    assert all(p<q for p,q in zip(times,times[1:])) and all(t.utcoffset() is not None for t in times)
    ds={"bar_time_convention":"exchange_local_bar_end","cutoff":times[-1].strftime("%Y-%m-%d %H:%M:%S"),
        "market":market,"period":"1h","schema_version":1,"symbol":sym,"timezone":ZONES[market]}
    ds["bars"]=[dict(zip(cols,line,strict=True))|dict(id=i,time=t.strftime("%Y-%m-%d %H:%M:%S"))
                for i,(line,t) in enumerate(zip(frame["data"][start:at+1],times,strict=True))]
    at=len(ds["bars"])-1
    end=at-int(measure_entry(ds["bars"],side)["proposal_bars"])
    return dict(market=market,symbol=sym,at=at,end=end,side=side,
                prefix=dict(dataset=ds,sha256=digest(ds))),dict(provider_source=proof["response_sha256"],
                 cached_payload=src["sha256"],snapshot=proof["snapshot_observed_at"],
                 historical_first_available_at=proof.get("historical_first_available_at","unknown"),
                 origin_start=start,origin_end=start+at)


def main():
    pools=defaultdict(list)
    histories=Counter()
    for m,s,p,src,ends in local():
        histories[m]+=1
        for at,side,day,cohort,distance in prospects(src["payload"],ends):
            hash_=sha256(f"{m}/{s}/{ends[at]}".encode()).hexdigest()
            # Select within independent calendar months, irrespective of model grades.
            pools[m,cohort].append((hash_,day,distance,p,at,side,m,s))
    picked=[]
    lineage={}
    used=set()
    dates=set()
    for key, rows in sorted(pools.items()):
        take=0
        for hash_,day,distance,p,at,d,m,s in sorted(rows):
            period=day[:7]
            if (m,s) in used or (m,period) in dates:
                continue
            src=json.loads(p.read_bytes())
            ends=[datetime.fromisoformat(t).astimezone(ZoneInfo(ZONES[m])).isoformat()
                  for t in src["payload"]["attrs"]["closed_bar_times"]]
            try:
                r,a=freeze(src,at,d,m,s,ends)
            except (AssertionError,OSError,ValueError):
                continue
            lineage[r["prefix"]["sha256"]]=a|dict(screen=key[1],input_file=p.name,calendar=period)
            picked.append(r)
            used.add((m,s))
            dates.add((m,period))
            take+=1
            if take==5:
                break
    OUT.mkdir(exist_ok=True)
    (OUT/"单品种裸图").mkdir(exist_ok=True)
    raw=OUT/"行情输入.json"
    with raw.open("x") as f:
        json.dump(picked,f,ensure_ascii=False,allow_nan=False)
    with (OUT/"抽样冻结.json").open("x") as f:
        json.dump(dict(count=len(picked),source=sha256(raw.read_bytes()).hexdigest(),cache_by_market=histories,
                       candidates={"/".join(k):len(v) for k,v in pools.items()},
                       hashes=lineage,method=sha256(Path(__file__).read_bytes()).hexdigest()),f,
                  ensure_ascii=False,indent=2)
    draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    draw.__globals__["OUT"]=OUT
    for r in picked:
        print(draw(r),r["side"],r["at"]+1,r["end"]-88,r["prefix"]["dataset"]["cutoff"],flush=True)
    print("independent historical snapshots",len(picked),histories,flush=True)


if __name__=="__main__":
    main()
