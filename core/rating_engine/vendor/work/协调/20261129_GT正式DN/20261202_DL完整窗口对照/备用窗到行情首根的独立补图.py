"""Find independent exact backup-window conflicts on available cached markets."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import runpy

from 历史已收时段抽样 import ROOT, exclusions, local, prospects, freeze
from 同次首收另源行情抽样 import OUT as EXISTING, previous_symbols
from 原自动终判与独立整理冲突补图 import inputs
from 新来源实际森林入参 import measure
from 截窗左缘前真实独立换层 import values, unbound
from 跨期回访间另有完整运行 import components
from 回访之间有独立实体换区 import confirm
from 旧突破候选回归验收 import read, write
from scripts.v3_benchmark.modular_v5.contracts import digest

HERE = Path(__file__).resolve().parent
OUT = HERE / "备用窗首根和实际换层补证"


def shape(chart,point):
    _,_,_,rule=components()
    a,d=point[:2]
    env=rule.__globals__
    b=chart["bars"][:a+1]
    v=env["evidence"](b,d,env["saved_heads"]())
    if not v["supported"]:
        return None
    confirmed = confirm(b,d,v)
    return (v["end"], confirmed) if confirmed else None


def native(r):
    pick=shape(r["chart"],r["point"])
    if pick is None:
        return None
    h=r["stamp"]
    at, side = r["point"][:2]
    v=measure(dict(chart=r["prefix"], id=h, point=(at,side)))
    raw=values(v["features"],v["keys"])
    return dict(geometry=pick,counts=raw,unbounded=unbound(raw,at),staged=v["stage"])


def main():
    used=exclusions()|previous_symbols()
    for p in HERE.glob("*/行情输入.json"):
        visible=read(p)
        if isinstance(visible,list):
            used.update((r["market"],r["symbol"].upper()) for r in visible if isinstance(r,dict)
                        and r.get("market") and r.get("symbol"))
    work=[]
    for m,s,c,full,p,t,d,h in inputs(used):
        work.append(dict(market=m,symbol=s,prefix=c,chart=full,stamp=h,
                         point=(t,d,h),dl=p["grades"]["dl"],source=digest(full)))
    results=[]
    count=Counter()
    with ProcessPoolExecutor(5,mp_context=get_context("spawn")) as pool:
        for r,v in zip(work,pool.map(native,work,chunksize=4),strict=True):
            count[r["market"]+"/total"]+=1
            if v is None:
                continue
            results.append(r|v)
            k=r["market"]+"/candidate"
            count[k]+=1
            if v["unbounded"]:
                count[k+"/unbounded"]+=1
                if v["staged"]=="S":
                    count[k+"/initial_S"]+=1
    OUT.mkdir(exist_ok=True)
    write(OUT / "现行缓存形态预检.json", dict(counts=count, all_shapes=results,
                                           code=sha256(Path(__file__).read_bytes()).hexdigest()))
    print(dict(count),flush=True)
    items=[r for r in results if r["unbounded"]]
    controls=[r for r in results if not r["unbounded"]]
    chosen=items+sorted(controls,key=lambda r:r["stamp"])[:4]
    if not chosen:
        return
    (OUT / "单品种裸图").mkdir(exist_ok=True)
    public=[]
    for row in chosen:
        m,s,c,h,pt=(row[k] for k in ("market","symbol","prefix","stamp","point"))
        public.append(dict(market=m,symbol=s,prefix=dict(dataset=c,sha256=h),
                           at=pt[0],side=pt[1],end=row["geometry"][0]))
    write(OUT / "行情输入.json", public)
    draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    draw.__globals__["OUT"]=OUT
    for row in public:
        print(draw(row),row["at"]+1,row["side"],row["end"]-88,flush=True)


if __name__ == "__main__":
    main()
