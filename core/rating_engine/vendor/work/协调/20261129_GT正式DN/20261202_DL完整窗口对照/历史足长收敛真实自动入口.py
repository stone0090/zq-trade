"""Generate naked charts only at the truly selected matching contraction."
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import runpy

from 足长收敛历史原图抽样 import OUT,QUEUE
from 原宽区回摆后的逐步收敛 import case
from 历史已收时段抽样 import ROOT
from 本轮已验DL基线 import automatic,result
from 多切点真实自动候选 import upstream
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain


def cold(row):
    chart=row["prefix"]["dataset"]
    upstream.cold.__globals__["weights"]()
    stamp,before=automatic(chart)
    assert stamp==row["prefix"]["sha256"]
    p=result(before)
    proof=case(chart,p) if p[1] in ("long","short") and isinstance(p[0],int) and p[0]>=96 else None
    return plain(dict(source=stamp,point=p,proof=proof,result=before))


def main():
    r=read(QUEUE)
    data=r["rows"]
    frozen=[]
    candidates=[]
    scopes=Counter()
    with ProcessPoolExecutor(min(6,len(data)),mp_context=get_context("spawn")) as pool:
        answers=list(pool.map(cold,data))
    for row,actual in zip(data,answers,strict=True):
        frozen.append(actual)
        p=actual["point"]
        scopes["geometry_auto" if actual["proof"] else "different_auto"]+=1
        if not actual["proof"]:
            continue
        at,d,h,g=p
        scopes["matching/"+g]+=1
        prefix=Context.freeze(row["prefix"]["dataset"],at,d).dataset
        assert digest(prefix)==h
        candidates.append(dict(market=row["market"],symbol=row["symbol"],at=at,side=d,
                        end=actual["proof"]["end"],prefix=dict(dataset=prefix,sha256=h)))
    (OUT/"单品种裸图").mkdir(exist_ok=True,parents=True)
    write(OUT/"行情输入.json",candidates)
    write(OUT/"实际终判冻结.json",dict(source=sha256(QUEUE.read_bytes()).hexdigest(),
       charts=sha256((OUT/"行情输入.json").read_bytes()).hexdigest(),scopes=scopes,terminal=frozen))
    draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    draw.__globals__["OUT"]=OUT
    for v in candidates:
        print(draw(v),v["side"],v["at"]+1,v["end"]-88,v["prefix"]["dataset"]["cutoff"],flush=True)
    print(dict(scopes),flush=True)


if __name__=="__main__":
    main()
