"""Use one verified separation whenever either DL stage counts both sides as one."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

from 本轮已验DL基线 import automatic,result
from 历史首破人工与自动验收 import RAW,RESULT
from 另源备用窗真实断层候选验收 import RESULT_FILE
from 回访之间有独立实体换区 import work as original_geometry
from 截窗左缘前真实独立换层 import inspect as initial_check
from 首根备用窗跨时段独立抽样 import OUT as INDEPENDENT
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import digest

HERE=Path(__file__).resolve().parent
REPORT=HERE/"独立换层初判和自动升档共同保护补证.json"


def replay(row):
    checked=initial_check(row)
    if checked and checked.get("applied"):
        return dict(early=True,old=checked["before"],new=checked["after"],witness=checked["witness"])
    later=original_geometry(row)
    if later:
        return dict(early=False,old=later["before"],new=later["after"],witness=later["proof"])
    src,out=automatic(row["chart"])
    assert src==digest(row["chart"])
    return dict(early=None,old=out,new=out,witness=None)


def parallel(tasks):
    if not tasks:
        return []
    with ProcessPoolExecutor(min(len(tasks),6),mp_context=get_context("spawn")) as pool:
        return list(pool.map(replay,tasks))


def main():
    private={r["symbol"]:r["prefix"]["dataset"] for r in read(INDEPENDENT/"行情输入.json")}
    history={r["prefix"]["sha256"]:r["prefix"]["dataset"] for r in read(RAW)}
    known=[]
    for r in read(RESULT_FILE)["rows"]:
        c=private[r["symbol"]] if r["independent"] else history[r["source"]]
        true=r["target"]
        p=tuple(r["point"])
        if r["actual"]["prior"][:3]!=list(p) or true not in ("C","S"):
            continue
        known.append(dict(chart=c,point=p,target=true,source=r["source"],
                          scope="independent" if r["independent"] else "found_before"))
    stats=Counter(n=len(known))
    output=[]
    for r,z in zip(known,parallel(known),strict=True):
        wanted=(*r["point"],r["target"])
        a,b=(result(z[k]) for k in ("old","new"))
        first=z["early"]
        stats.update(early=first is True,conditional=first is False,changed=a!=b,
                     gain=a!=wanted==b,loss=a==wanted!=b,
                     independent_gain=r["scope"]=="independent" and a!=wanted==b)
        print(r["chart"]["symbol"],a[:2]+a[-1:],b[:2]+b[-1:],first,flush=True)
        output.append({k:v for k,v in r.items() if k!="chart"}|dict(symbol=r["chart"]["symbol"],
                      before=a,after=b,details=z))
    write(REPORT,dict(stats=stats,rows=output,earlier=sha256(RESULT_FILE.read_bytes()).hexdigest(),
                      working=sha256(Path(__file__).read_bytes()).hexdigest()))
    print(dict(stats),flush=True)


if __name__=="__main__":
    main()
