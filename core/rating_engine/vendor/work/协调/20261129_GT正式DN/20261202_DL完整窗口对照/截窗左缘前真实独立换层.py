"""Test removing unbounded backup evidence after an independently confirmed full move."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch

from 本轮已验DL基线 import accepted,automatic,result
from 历史首破人工与自动验收 import RAW,RESULT
from 跨期回访间另有完整运行 import components
from 回访之间有独立实体换区 import confirm,proposed
from 多切点真实自动候选 import measure_at
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE = Path(__file__).resolve().parent
OUT = HERE/"真正无起点的备用窗跨实际断层复算.json"
WINDOWS=("v3_count","w32_count","w64_count","w96_count")


def values(vector,keys):
    return tuple(int(vector[keys.index(k)]) for k in WINDOWS)


def unbound(counts, at):
    return (0 < counts[0] < 90 and any(v == at for v in counts[1:]) and
            all(0 < v < 90 or v == at for v in counts[1:]))


def inspect(job):
    c = job["chart"]
    point = tuple(job["point"])
    t,d,h=point
    assert digest(Context.freeze(c,t,d).dataset)==h
    w,env,native,grade=components()
    base = c["bars"][:t+1]
    g = grade.__globals__
    geometry = g["evidence"](base,d,g["saved_heads"]())
    witness = confirm(base,d,geometry) if geometry.get("supported") else None
    if not witness:
        return None
    right=geometry["end"]
    actual=measure_at(c,point)
    counts=values(actual["features"],actual["keys"])
    if not unbound(counts,t):
        return dict(counts=counts, stage=actual["stage"], right=right,applied=False)
    source,old=automatic(c)
    assert source==digest(c)
    old_point=result(old)
    if old_point!=(*point,"S"):
        return dict(counts=counts,stage=actual["stage"],right=right,applied=False,
                    chosen=old_point)
    joint=w.deps.at.__globals__["fixed"].joint
    base_score=joint.score_entry
    applications=[]
    geometries=[]

    def replace(record,heads,dl_override=None):
        reply=base_score(record,heads,dl_override)
        if record["sha"]!=h or dl_override is not None or reply["dl"]!="S":
            return reply
        lengths=values(record["vector"],heads["features"])
        if not unbound(lengths,t):
            return reply
        revised=base_score(record,heads,"C")
        assert revised["dl"]=="C"
        applications.append(lengths)
        return revised

    def review(bars,direction,before,heads,add_displacement=True):
        dl,flags=grade(bars,direction,before,heads,add_displacement=add_displacement)
        if bars!=base or direction!=d or (before,dl)!=("C","S") or not applications:
            return dl,flags
        if not flags["long"] or flags["reset"] or flags["displacement"]:
            return dl,flags
        geometries.append(flags)
        return before,dict(flags,long=False)

    with patch.object(joint,"score_entry",replace),patch.dict(native.__globals__,grade_at=review),patch.dict(env,grade_at=review):
        s,new=automatic(c)
    assert s==source
    return plain(dict(counts=counts,stage=actual["stage"],right=right,
                      applied=bool(applications),head=applications,geometry=geometries,
                      prior=old_point,final=result(new),witness=witness,
                      before=old,after=new))


def sources():
    dev,old=accepted("development")
    for r in dev:
        p=result(old[r["id"]])
        if p[-1]=="S":
            yield dict(symbol=r["dataset"]["symbol"],group="development",chart=r["dataset"],
                       point=p[:3],target="S")
    for r in proposed():
        yield dict(symbol=r["symbol"],group=r["scope"],chart=r["chart"],point=r["point"],target=r["grade"])
    chart={r["prefix"]["sha256"]:r["prefix"]["dataset"] for r in read(RAW)}
    for r in read(RESULT)["records"]:
        manual=r["human"]
        if "reference" not in r or r["reference"][:3]!=r["automatic"][:3] or manual["grade"] not in ("S","C"):
            continue
        yield dict(symbol=r["symbol"], group="latest_history",chart=chart[r["source"]],
                   point=r["automatic"][:3],target=manual["grade"])


def main():
    work=list(sources())
    tallies=defaultdict(Counter)
    excerpts=[]
    with ProcessPoolExecutor(5,mp_context=get_context("spawn")) as pool:
        for r, trial in zip(work,pool.map(inspect,work,chunksize=4),strict=True):
            stat=tallies[r["group"]]
            stat["total"]+=1
            if trial is None:
                continue
            stat.update(geometric=1,applied=trial["applied"])
            if "prior" in trial:
                ref=(*r["point"],r["target"])
                prior,new=(tuple(trial[k]) for k in ("prior","final"))
                stat.update(gain=prior!=ref==new,loss=prior==ref!=new,changed=prior!=new)
                print(r["symbol"], r["target"], prior[-1], new[-1], trial["counts"], flush=True)
            excerpts.append({k:v for k,v in r.items() if k!="chart"}|dict(trial=trial))
    write(OUT,dict(code=sha256(Path(__file__).read_bytes()).hexdigest(),tallies=tallies,details=excerpts))
    print({k:dict(v) for k,v in tallies.items()},flush=True)


if __name__=="__main__":
    main()
