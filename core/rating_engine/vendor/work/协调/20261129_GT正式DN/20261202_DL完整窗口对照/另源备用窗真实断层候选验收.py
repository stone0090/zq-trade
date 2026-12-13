"""Verify the exact fallback-window hypothesis through original full histories."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

from 本轮已验DL基线 import automatic,result
from 历史首破人工与自动验收 import labels,RAW,RESULT
from 同次首收另源候选验收 import verify_file
from 首根备用窗跨时段独立抽样 import OUT
from 截窗左缘前真实独立换层 import inspect
from 旧突破候选回归验收 import read,write

RESULT_FILE=OUT/"真窗断层完整行情验收.json"


def measuring(row):
    try_ = inspect(row)
    if try_ is not None and "prior" in try_:
        return try_
    source,base=automatic(row["chart"])
    assert source==row["source"]
    return (try_ or {})|dict(prior=result(base),final=result(base),applied=False)


def main():
    freeze=OUT/"裸图冻结.sha256"
    verify_file(freeze)
    meta=labels(OUT/"固定入口逐图参考.md")
    queue=[]
    for record in read(OUT/"行情输入.json"):
        s,point=record["symbol"],(*[record[k] for k in ("at","side")],record["prefix"]["sha256"])
        target=meta[s]
        assert point[:2]==(target["at"],target["side"])
        queue.append(dict(symbol=s, chart=record["prefix"]["dataset"], point=point,
                          source=point[-1], target=target["grade"], independent=True))
    charts={r["prefix"]["sha256"]:r["prefix"]["dataset"] for r in read(RAW)}
    for x in read(RESULT)["records"]:
        if x.get("reference") and x["reference"][:3]==x["automatic"][:3] and x["human"]["grade"]=="C" and x["automatic"][-1]=="S":
            queue.append(dict(symbol=x["symbol"],chart=charts[x["source"]],point=x["reference"][:3],
                              source=x["source"],target=x["human"]["grade"],independent=False))
    with ProcessPoolExecutor(min(len(queue),5),mp_context=get_context("spawn")) as pool:
        answers=list(pool.map(measuring,queue))
    n=Counter()
    data=[]
    for r,v in zip(queue,answers,strict=True):
        a,b=tuple(v["prior"]),tuple(v["final"])
        expected=(*r["point"],r["target"])
        aligned=a[:3]==expected[:3]
        hard=r["independent"] and aligned and r["target"] in ("C","S")
        n.update(independent=r["independent"], hard=hard, aligned=r["independent"] and aligned,
                 correct_before=hard and a==expected,correct_after=hard and b==expected,
                 gain=hard and a!=expected==b,loss=hard and a==expected!=b,
                 changed=r["independent"] and a!=b)
        print(r["symbol"],r["target"],a[:2]+a[-1:],b[:2]+b[-1:],v.get("counts"),flush=True)
        data.append({k:x for k,x in r.items() if k!="chart"}|dict(actual=v))
    write(RESULT_FILE,dict(totals=n, rows=data, source=sha256(freeze.read_bytes()).hexdigest(),
                          candidate=sha256(Path(inspect.__code__.co_filename).read_bytes()).hexdigest()))
    print(dict(n),flush=True)


if __name__=="__main__":
    main()
