"""Pre-register directional strata the original month cap left empty."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context

from 历史已收时段抽样 import datetime,ZoneInfo,ZONES,freeze
from 历史自动终判队列 import OUT,RAW,REPLAY,enrollment,cold,read,write
from scripts.v3_benchmark.modular_v5.contracts import Context,digest

EXTRA=OUT/"市场方向补足来源冻结.json"
RESULT=OUT/"市场方向补足实际回执.json"


def prepare():
    original=read(RAW)["records"]
    used={(r["market"],r["symbol"]) for r in original}
    original_strata=Counter(tuple(r["sampling"]["arm"]) for r in original)
    _,pools=enrollment()
    chosen=[]
    for arm,options in sorted(pools.items()):
        m,d,regime=arm
        if m=="cn" or original_strata[arm]:
            continue
        terms=Counter()
        tally=0
        for token,at,day,symbol,p in sorted(options):
            if (m,symbol) in used or terms[day]>=1 or terms[day[:7]]>=3:
                continue
            src=read(p)
            ends=[datetime.fromisoformat(x).astimezone(ZoneInfo(ZONES[m])).isoformat()
                  for x in src["payload"]["attrs"]["closed_bar_times"]]
            try:
                row,ledger=freeze(src,at,d,m,symbol,ends)
            except (AssertionError,ValueError,OSError):
                continue
            chosen.append(dict(row,receipt=ledger,sampling=dict(arm=arm,day=day,digest=token)))
            used.add((m,symbol))
            terms[day]+=1
            terms[day[:7]]+=1
            tally+=1
            if tally>=6:
                break
    assert len(chosen)>0
    write(EXTRA,dict(records=chosen,original=sha256(RAW.read_bytes()).hexdigest(),
                    method=sha256(__file_bytes()).hexdigest()))
    print("extra directional sources",dict(Counter("/".join(r["sampling"]["arm"]) for r in chosen)),flush=True)


def __file_bytes():
    from pathlib import Path
    return Path(__file__).read_bytes()


def run():
    archive=read(EXTRA)
    assert archive["original"]==sha256(RAW.read_bytes()).hexdigest()
    q=archive["records"]
    out=[]
    with ProcessPoolExecutor(4,mp_context=get_context("spawn")) as pool:
        for item,datum in zip(q,pool.map(cold,q),strict=True):
            out.append(dict(market=item["market"],symbol=item["symbol"],**datum))
    write(RESULT,dict(input=sha256(EXTRA.read_bytes()).hexdigest(),scored=out))
    print("extra directional historical results",len(out),flush=True)


if __name__=="__main__":
    import sys
    {"prepare":prepare,"run":run}[sys.argv[1]]()
