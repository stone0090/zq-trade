"""Test when all late promotion pairs span a move away from their actual initial range."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch

import numpy as np

from 本轮已验DL基线 import BASE,accepted,automatic,result
from 跨期回访间另有完整运行 import components,earlier_cases,new_cases
from 历史回旧层与真换层读数 import selected
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE=Path(__file__).resolve().parent
PROOF=HERE/"回访两端各自实体换区补证.json"


def confirm(bars,side,event):
    if not event.get("supported"):
        return None
    stop=event["end"]
    price=np.array([[x[k] for k in ("Open","Close","High","Low")] for x in bars[:stop+1]])
    o,c,h,l=price.T
    u=float(np.median((h-l)[-90:]))
    if u<=0:
        return None
    sign=-1 if side=="long" else 1
    level=event["edge"]
    far,near=(h,l) if sign==1 else (l,h)
    far,near,body=(np.round(sign*(x-level)/u,9) for x in (far,near,(o+c)/2))
    after=[]
    for a in event["early"]:
        start,turn,finish=a
        start=max(event["starts"][0],turn-32,0)
        before=far[start:finish+1]
        old_trade=body[start:finish+1]
        if len(before)<8:
            return None
        rail=float(max(before))
        typical_body_rail=float(np.quantile(old_trade,.9))
        buffer=max(.5,(rail-typical_body_rail)*.5)
        for b in event["late"]:
            left,peak,end=b
            if peak-turn+1<90:
                continue
            lo,hi=finish+1,left
            if hi-lo<12:
                return None
            valid=[]
            # Real repeated occupation beyond the old outer edge is stronger
            # than hitting the original threshold once after a long absence.
            for j in range(lo,hi-11):
                take=slice(j,j+12)
                outside=near[take]>rail+buffer
                paid=body[take]>rail+buffer
                if np.count_nonzero(outside)<6 or not np.all(paid):
                    continue
                if not (outside[:6].any() and outside[6:].any()):
                    continue
                old_visits=min(np.count_nonzero(body[max(j-12,lo):j]>rail+buffer),12)
                if np.ptp(body[take])<1 and old_visits==0:
                    continue
                valid.append((j,j+11,int(np.count_nonzero(outside))))
            if not valid:
                return None
            after.append(dict(early=a,late=b,bounds_are=(start,finish),rail=level+sign*rail*u,
                              exact_area=valid,key=edge_key(event,turn,peak)))
    return after or None


def edge_key(e,first,last):
    return (e["starts"][0],first,last)


def work(item):
    chart,point=item["chart"],tuple(item["point"])
    w,public,native,grade=components()
    t,d,h=point
    proof_bars=chart["bars"][:t+1]
    g=grade.__globals__
    evidence=g["evidence"](proof_bars,d,g["saved_heads"]())
    premise=confirm(proof_bars,d,evidence)
    if not premise:
        return None
    stamp,old=automatic(chart)
    assert stamp==digest(chart)
    a=result(old)
    if item.get("checked"):
        assert a[:3]==point
    if a!=(*point,"S"):
        return plain(dict(got=a,proof=premise,before=old,after=old,calls=[]))
    activated=[]
    def correction(bars,side,before,heads,add_displacement=True):
        updated,flags=grade(bars,side,before,heads,add_displacement=add_displacement)
        if bars!=proof_bars or side!=d or (before,updated)!=("C","S"):
            return updated,flags
        assert flags["long"] and not flags["reset"] and not flags["displacement"]
        activated.append(flags)
        return before,dict(flags,long=False)

    with patch.dict(native.__globals__,grade_at=correction),patch.dict(public,grade_at=correction):
        verify,new=automatic(chart)
    assert verify==stamp
    q=result(new)
    if q[:3]!=point:
        new=old
    return plain(dict(got=q,proof=premise,before=old,after=new,calls=activated))


def proposed():
    candidates={}
    for r in [*earlier_cases(),*new_cases()]:
        candidates[(r["scope"],r["point"][-1])]=r
    for symbol,chart,point,grade,auto in selected():
        if grade in ("C","S"):
            candidates["new_history",point[-1]]=dict(symbol=symbol,chart=chart,point=point,grade=grade,
                                                      scope="new_history",checked=True)
    return list(candidates.values())


def main():
    tasks=proposed()
    scores=Counter(n=len(tasks))
    rows=[]
    with ProcessPoolExecutor(7,mp_context=get_context("spawn")) as pool:
        pending=pool.map(work,tasks,chunksize=2)
        for r,x in zip(tasks,pending,strict=True):
            if x is None:
                continue
            a,b=result(x["before"]),result(x["after"])
            want=(*r["point"],r["grade"])
            scores.update(nominated=1,played=bool(x["calls"]),gain=a!=want==b,loss=b!=want==a)
            rows.append(dict(symbol=r["symbol"],scope=r["scope"],before=a,after=b,reference=want,actual=x))
            print(r["symbol"],"grade",r["grade"],a[-1],b[-1],"calls",len(x["calls"]),flush=True)
    write(PROOF,dict(code=sha256(Path(__file__).read_bytes()).hexdigest(),counts=scores,changed=rows))
    print(dict(scores),flush=True)


if __name__=="__main__":
    main()
