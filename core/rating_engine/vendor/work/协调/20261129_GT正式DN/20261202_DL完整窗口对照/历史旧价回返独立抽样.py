"""Find unreviewed historical native shelf resets before looking at their grades."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

from 历史已收时段抽样 import local,prospects,freeze,datetime,ZoneInfo,ZONES
from 历史自动终判队列 import RAW
from 历史终判市场方向补足 import EXTRA
from 回到早中晚实价时保留旧整理 import pieces, returns
from 晚段换层用独立裸图核验 import OUT as LATEST
from 旧突破候选回归验收 import read,write

HERE=Path(__file__).resolve().parent
OUT=HERE/"历史换层回返补证"
RAW_CUTS=OUT/"完整行情提名冻结.json"


def potentially_settled(work):
    market,symbol,origin,date_cutoffs,possible=work
    _,shift,measure_entry=pieces()
    raw=origin["payload"]["frame"]
    keys=raw["columns"]
    bars=[dict(zip(keys,r,strict=True)) for r in raw["data"]]
    count=Counter()
    chosen={}
    for at,d,day,_regime,_spread in possible:
        scope=bars[at-299:at+1]
        end=299-int(measure_entry(scope,d)["proposal_bars"])
        seen=shift.witness(scope,end).get("whole_not_revisited")
        count["scanned"]+=1
        if not seen:
            continue
        strong=bool(returns(scope,seen))
        count["original_reset"]+=1
        count["return_support"]+=strong
        arm=(market,d,strong)
        token=sha256(f"late-reset-v1/{market}/{symbol}/{date_cutoffs[at]}".encode()).hexdigest()
        if arm not in chosen or token<chosen[arm][0]:
            chosen[arm]=(token,symbol,at,day,seen)
    return count,chosen


def main():
    excluded={(r["market"],r["symbol"]) for path in (RAW,EXTRA) for r in read(path)["records"]}
    excluded.update((r["market"],r["symbol"]) for r in read(LATEST/"行情输入.json"))
    work=[]
    sources={}
    for m,s,path,data,ends in local():
        if (m,s) in excluded:
            continue
        possible=list(prospects(data["payload"],ends))
        if possible:
            work.append((m,s,data,ends,possible))
            sources[m,s]=path
    count=Counter()
    cases=defaultdict(list)
    with ProcessPoolExecutor(8,mp_context=get_context("spawn")) as pool:
        for i,(n,found) in enumerate(pool.map(potentially_settled,work,chunksize=6),1):
            count.update(n)
            for arm,candidate in found.items():
                cases[arm].append(candidate)
            if i%120==0:
                print("historical symbols",i,"/",len(work),dict(count),flush=True)
    chosen=set()
    accepted=[]
    for (m,d,yes), candidates in sorted(cases.items(),key=lambda r:(not r[0][-1],r[0])):
        date=Counter()
        kept=0
        available=sorted(candidates)
        for token,s,at,day,old in available:
            if (m,s) in chosen or date[day]>=2:
                continue
            src=read(sources[m,s])
            try:
                days=[datetime.fromisoformat(t).astimezone(ZoneInfo(ZONES[m])).isoformat()
                      for t in src["payload"]["attrs"]["closed_bar_times"]]
                item,reference=freeze(src,at,d,m,s,days)
            except (AssertionError,ValueError,OSError):
                continue
            date[day]+=1
            kept+=1
            chosen.add((m,s))
            accepted.append(dict(item,lineage=reference,geometry=old,return_shaped=yes,
                                 sampling_digest=token))
            if kept>=5:
                break
    OUT.mkdir(exist_ok=True)
    write(RAW_CUTS,dict(rows=accepted,counts=count,
                       available={str(k):len(v) for k,v in cases.items()},
                       files={x.name:sha256(x.read_bytes()).hexdigest() for x in
                              (Path(__file__),Path(returns.__code__.co_filename))}))
    print("raw historic proposals",dict(count),[(z["market"],z["symbol"],z["side"],z["return_shaped"])
                                              for z in accepted],flush=True)


if __name__=="__main__":
    main()
