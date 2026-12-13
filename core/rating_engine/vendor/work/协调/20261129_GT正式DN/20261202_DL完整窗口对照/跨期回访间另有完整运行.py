"""Keep the preliminary DL when every supporting revisit pair spans a distinct excursion."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch

import numpy as np

from 本轮已验DL基线 import BASE,accepted,automatic,receipt,result
from 多切点真实自动候选 import upstream
from 旧突破候选回归验收 import check_before,read,write
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain
from 新来源实际森林入参 import market_sources
from 同段起点新来源实际输入 import sources
from 多切点真实自动候选 import supplementary

HERE=Path(__file__).resolve().parent
PRE=HERE/"跨期回访完整离区预检.json"
GIVEN=HERE/"反向运行跨期回访完整补证.json"
RESHAPE=HERE/"跨期回访运行行情不变量.json"
LOCK=HERE/"跨期回访间另有运行冻结.json"
NEW=("历史已收成交分段","历史同段双沿证据")


def opposite_move(bars,side,v):
    sign=1 if side=="short" else -1
    ar=np.asarray([[r[k] for k in ("Open","Close","High","Low")] for r in bars[:v["end"]+1]],
                   dtype=float)
    o,c,h,l=ar.T
    w=np.median((h-l)[-32:])
    if w<=0:
        return None
    raw_h,raw_l=(h,l) if sign==1 else (-l,-h)
    middle=(o+c)/2
    # Treat prices in typical completed-candle ranges, avoiding denomination thresholds.
    around=sign*v["edge"]
    front=np.round((raw_h-around)/w,9)
    back=np.round((raw_l-around)/w,9)
    body=np.round((sign*middle-around)/w,9)
    proof=[]
    for early in v["early"]:
        first=early[1]
        for late in v["late"]:
            finish=late[1]
            if finish-first+1<90:
                continue
            after=early[2]+1
            before=late[0]
            if before-after<12:
                return None
            # First respect the opposite outer wick of two historical scopes.
            # A later whole-price move of a further half of that actual width
            # is stronger than a wick nearing the other edge of one range.
            left_outer=max(float(np.max(front[max(0,first-k):after])) for k in (24,48))
            if left_outer<=0:
                return None
            border=left_outer+max(1,left_outer/2)
            farside=np.flatnonzero(back[after:before]>border)+after
            pairs=farside[:-1][np.diff(farside)==1]
            if len(pairs)<2:
                return None
            begin=int(pairs[0])
            end=int(pairs[-1]+1)
            if end-begin<5 or np.any(body[begin:end+1]<=left_outer):
                return None
            proof.append(dict(early=early,late=late,departed=[begin,end],
                              preserved_old_outer=float(sign*(around+left_outer*w)),
                              fully_new_edge=float(sign*(around+border*w)),
                              observed_far_side=[int(i) for i in farside]))
    return proof or None


def components():
    upstream.cold.__globals__["weights"]()
    w=upstream.clock.runtime()
    env=w.ty.sf.lk.pt.release.rate.__globals__
    legacy=env["rate_original"]
    grade=env["grade_at"]
    return w, env, legacy, grade


def inspect(c,point):
    _,_,_,grade=components()
    t,d=point[:2]
    b=c["bars"][:t+1]
    g=grade.__globals__
    event=g["evidence"](b,d,g["saved_heads"]())
    reset=opposite_move(b,d,event) if event["supported"] else None
    return dict(boundaries=reset,event=event) if reset else None


def do_work(item):
    c=item["chart"]
    point=tuple(item["point"])
    nomination=inspect(c,point)
    if nomination is None:
        return None
    w,env,legacy,original=components()
    t,d,h=point
    assert h==digest(Context.freeze(c,t,d).dataset)
    source=digest(c)
    observed=[]
    _,before=automatic(c)
    prior=result(before)
    if item.get("is_automatic"):
        assert prior[:3]==point
    if prior!=(*point,"S"):
        return plain(dict(proof=nomination,played=False,before=before,after=before,blocked=[]))
    b=c["bars"][:t+1]
    def corrected(visible,side,grade,heads,add_displacement=True):
        result_,flags=original(visible,side,grade,heads,add_displacement=add_displacement)
        if (grade,result_,side)==("C","S",d) and visible==b:
            assert flags["long"] and not flags["reset"] and not flags["displacement"]
            observed.append(dict(before=result_,after=grade,signals=flags))
            return grade,dict(flags,long=False)
        return result_, flags
    with patch.dict(legacy.__globals__,grade_at=corrected), patch.dict(env,grade_at=corrected):
        other,after=automatic(c)
    assert source==other
    assert (not observed and result(after)==prior) or observed
    return plain(dict(proof=nomination,played=True,before=before,after=after,blocked=observed))


def earlier_cases():
    used=set()
    for row in (*market_sources(),*sources(),*supplementary().values()):
        k=row["id"]
        g=row.get("truth",row.get("grade"))
        if k in used or g not in ("C","S"):
            continue
        used.add(k)
        c=row["chart"]
        t,d=row["point"][:2]
        h=digest(Context.freeze(c,t,d).dataset)
        yield dict(symbol=row["symbol"],chart=c,point=(t,d,h),grade=g,
                   scope=row.get("role") or "new_bounds")


def new_cases():
    for folder in NEW:
        archive=HERE/folder
        shots=read(archive/"行情输入.json")
        proof=read(archive/"起点区间人工参考.json")
        assert sha256((archive/"行情输入.json").read_bytes()).hexdigest()==proof["input"]
        refs={r["id"]:r for r in proof["rows"]}
        notes=archive/("裸图判读.md" if folder.endswith("证据") else "裸图逐例判读.md")
        assert sha256(notes.read_bytes()).hexdigest()==proof["notes"]
        for item in shots:
            c=item["prefix"]["dataset"]
            ref=refs[item["prefix"]["sha256"]]
            t,d=ref["point"]
            yield dict(symbol=item["symbol"],chart=c,point=(t,d,ref["id"]),grade=ref["grade"],scope=folder)


def pool(q):
    with ProcessPoolExecutor(min(len(q),6),mp_context=get_context("spawn")) as p:
        return list(p.map(do_work,q,chunksize=2))


def outside():
    work=[*earlier_cases(),*new_cases()]
    controls=[]
    counts=Counter(n=len(work))
    for item,x in zip(work,pool(work),strict=True):
        if x is None:
            continue
        a,b=result(x["before"]),result(x["after"])
        g=(*item["point"],item["grade"])
        counts.update(nominated=1,blocked=bool(x["blocked"]),gain=a!=g==b,loss=a==g!=b,changed=a!=b)
        controls.append({k:v for k,v in item.items() if k!="chart"}|dict(before=a,after=b,receipt=x))
        print(item["symbol"],item["grade"],a[:2]+(a[-1],),b[:2]+(b[-1],),len(x["blocked"]),flush=True)
    write(GIVEN,dict(counts=counts,rows=controls,program=sha256(Path(__file__).read_bytes()).hexdigest()))
    print("independent",dict(counts),flush=True)


if __name__=="__main__":
    outside()
