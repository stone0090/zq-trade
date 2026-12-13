"""Require an independent price shelf at the native late DL reset."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch

import numpy as np

from 本轮已验DL基线 import automatic,result
from 多切点真实自动候选 import upstream
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE=Path(__file__).resolve().parent
OUT=HERE/"早中晚回访抑制晚段换层回执.json"


def episodes(mask,left,right,minimum):
    here=np.flatnonzero(mask[left:right])+left
    intervals=np.split(here,np.flatnonzero(np.diff(here)!=1)+1)
    return [[int(p[0]),int(p[-1])] for p in intervals if len(p)>=minimum]


def returns(bars,old):
    if not old or not old["actual_reentry"]:
        return None
    q,start,end,u=(old[k] for k in ("q","cut","end","unit"))
    if u<=0 or start-q<16 or end-start<8:
        return None
    p=np.asarray([[k["Open"],k["Close"]] for k in bars[:end+1]],dtype=float)
    closing=p[:,1]
    paid=(p[:,0]+closing)/2
    level=paid[q]
    magnitude=np.maximum(abs(paid-level),abs(closing-level))/u
    near=np.round(magnitude,9)<=1
    before=episodes(near,max(0,q-90),q-3,2)
    middle=episodes(near,q+8,start-7,2)
    later=episodes(near,start,end+1,3)
    if not (before and middle and later):
        return None
    # The recurrence episodes have to be separated by an actual departure,
    # and the last return must exist without including the launch candle.
    for a,b in ((before[-1][-1],middle[0][0]),(middle[-1][-1],later[0][0])):
        if not np.any(magnitude[a+1:b]>=2):
            return None
    return dict(prior=before,middle=middle,after=later,
                level=float(level),unit=u,original=old)


def pieces():
    upstream.cold.__globals__["weights"]()
    w=upstream.clock.runtime()
    import 独立破位后的新段接入 as shift
    from v3_entry_events import measure_entry
    return w,shift,measure_entry


def replay(chart,point):
    w,shift,measure_entry=pieces()
    _,d,h=point
    t=point[0]
    facts=chart["bars"][:t+1]
    end=t-int(measure_entry(facts,d)["proposal_bars"])
    original=shift.witness
    original_reset=original(facts,end).get("whole_not_revisited")
    proof=returns(facts,original_reset)
    if proof is None:
        return None
    full,before=automatic(chart)
    assert full==digest(chart)
    old=result(before)
    if old!=(*point,"C"):
        return plain(dict(source=full,point=point,proof=proof,before=before,after=before,activated=[]))
    activated=[]
    def decision(bars,stop):
        v=original(bars,stop)
        if stop!=end or len(bars)!=t+1 or bars!=facts:
            return v
        if returns(bars,v.get("whole_not_revisited"))!=proof:
            return v
        activated.append(proof)
        return {k:q for k,q in v.items() if k!="whole_not_revisited"}

    with patch.object(shift,"witness",decision):
        digest_,after=automatic(chart)
    assert digest_==full
    updated=result(after)
    if updated[:3]!=tuple(point):
        after=before
    return plain(dict(source=full,point=point,proof=proof,before=before,after=after,
                      activated=activated,intervention_terminal=updated))


def history():
    from 历史回旧层与真换层读数 import selected
    for symbol,chart,point,grade,old in selected():
        yield dict(symbol=symbol,chart=chart,point=tuple(point),grade=grade,old=old)


def actual(r):
    c=tuple(r["point"])
    result_map=replay(r["chart"],c)
    if result_map is None:
        return None
    a,b=[result(result_map[key]) for key in ("before","after")]
    if r.get("checked_entrance"):
        assert a==(*c,r["old"])
    return plain({k:r[k] for k in ("symbol","point","grade","old")}|dict(
            before=a,after=b,actual=result_map,truth=(*c,r["grade"])))


def run(jobs):
    with ProcessPoolExecutor(min(6,len(jobs)),mp_context=get_context("spawn")) as pool:
        return list(pool.map(actual,jobs,chunksize=2))


def main():
    jobs=list(history())
    for r in jobs:
        r["checked_entrance"]=True
    changes=[]
    metric=Counter(n=len(jobs))
    for r in run(jobs):
        if r is None:
            continue
        a,b,p=(tuple(r[k]) for k in ("before","after","truth"))
        metric.update(nominated=1,changed=a!=b,actual_direct=bool(r["actual"]["activated"]),
                      gain=a!=p==b,loss=a==p!=b)
        print(r["symbol"],r["grade"],a[:2]+(a[-1],),b[:2]+(b[-1],),
              bool(r["actual"]["activated"]),flush=True)
        changes.append(r)
    write(OUT,dict(code=sha256(Path(__file__).read_bytes()).hexdigest(),count=metric,changes=changes))
    print(dict(metric),flush=True)


if __name__=="__main__":
    main()
