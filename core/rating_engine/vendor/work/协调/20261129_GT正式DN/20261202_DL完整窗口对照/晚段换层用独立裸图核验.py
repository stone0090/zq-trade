"""Find new matched cases and controls for the old late independent-shelf check."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import runpy

from 回到早中晚实价时保留旧整理 import pieces,returns
from 原自动终判与独立整理冲突补图 import inputs,ROOT
from 历史已收时段抽样 import exclusions
from 历史自动终判队列 import RAW,REPLAY
from 历史终判市场方向补足 import EXTRA
from 旧突破候选回归验收 import read,write
from scripts.v3_benchmark.modular_v5.contracts import digest

HERE=Path(__file__).resolve().parent
OUT=HERE/"晚段换层另批独立复核"


def assess(item):
    _,shift,measure=pieces()
    m,s,prefix,full,t,d,h=item
    bars=prefix["bars"]
    assert len(bars)==t+1
    end=t-int(measure(bars,d)["proposal_bars"])
    raw=shift.witness(bars,end).get("whole_not_revisited")
    if not raw:
        return None
    return dict(market=m,symbol=s,prefix=dict(dataset=prefix,sha256=h),full=full,at=t,side=d,end=end,
                witness=raw,promote=bool(returns(bars,raw)))


def collect():
    banned=exclusions()
    for file in (RAW,EXTRA):
        banned.update((x["market"],x["symbol"].upper()) for x in read(file)["records"])
    return [(m,s,prefix,full,t,d,h) for m,s,prefix,full,old,t,d,h in inputs(banned)
            if old["grades"]["dl"]=="C"]


def main():
    jobs=collect()
    table=defaultdict(list)
    count=Counter()
    with ProcessPoolExecutor(8,mp_context=get_context("spawn")) as p:
        for i,(item,out) in enumerate(zip(jobs,p.map(assess,jobs,chunksize=4),strict=True),1):
            m,s,_,_,_,d,h=item
            count[m+"/"+d+"/available"]+=1
            if out:
                name="returns" if out["promote"] else "control"
                count[m+"/"+d+"/"+name]+=1
                table[m,d,name].append(out)
            if i%250==0:
                print("cached candidate points scanned",i,"/",len(jobs),flush=True)
    visible=[]
    full={}
    chosen=Counter()
    for (m,d,name),available in sorted(table.items()):
        dates=Counter()
        for r in sorted(available,key=lambda z:z["prefix"]["sha256"]):
            day=r["prefix"]["dataset"]["cutoff"][:10]
            if dates[day]>=2 or chosen[m,d,name]>=3:
                continue
            dates[day]+=1
            chosen[m,d,name]+=1
            h=r["prefix"]["sha256"]
            full[h]=dict(chart=r["full"],digest=digest(r["full"]),witness=r["witness"],predicted=r["promote"])
            visible.append({k:r[k] for k in ("market","symbol","prefix","at","side","end")})
    assert visible
    (OUT/"单品种裸图").mkdir(exist_ok=True,parents=True)
    f=OUT/"行情输入.json"
    g=OUT/"完整行情与选择依据.json"
    write(f,sorted(visible,key=lambda z:(z["market"],z["symbol"])))
    write(g,full)
    write(OUT/"抽样冻结.json",dict(n=len(visible),eligible=len(jobs),info=count,
              accepted={str(k):v for k,v in chosen.items()},
              links={a.name:sha256(a.read_bytes()).hexdigest() for a in (f,g,Path(__file__),
                     Path(returns.__code__.co_filename))}))
    draw=runpy.run_path(str(ROOT/"20261130_DL反例补样"/"准备裸图.py"))["draw"]
    draw.__globals__["OUT"]=OUT
    for r in sorted(visible,key=lambda z:(z["market"],z["symbol"])):
        print(draw(r),r["side"],r["at"]+1,r["end"]-88,r["prefix"]["dataset"]["cutoff"],flush=True)
    print(dict(count),len(visible),flush=True)


if __name__=="__main__":
    main()
