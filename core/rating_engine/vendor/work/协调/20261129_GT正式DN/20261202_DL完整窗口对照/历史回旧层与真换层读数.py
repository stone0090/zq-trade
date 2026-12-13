"""Compare the actual gap's paid prices against the earlier pre-existing range."""
from pathlib import Path

import numpy as np

from 历史自动终判队列 import OUT,RAW,read,write
from 历史终判市场方向补足 import EXTRA
from 多切点真实自动候选 import upstream

HERE=Path(__file__).resolve().parent


def selected():
    history={r["prefix"]["sha256"]:r["prefix"]["dataset"] for f in (RAW,EXTRA)
               for r in read(f)["records"]}
    official=read(OUT/"人工"/"冻结人工与实际终判对照.json")["rows"]
    for r in official:
        yield r["symbol"],history[r["source"]],r["point"],r["reference"],r["machine"]
    region=HERE/"原自动终判分歧新图"
    reference=read(region/"自动终判分歧实际回执.json")["rows"]
    chart=read(region/"带全截止自动原行情.json")
    for r in reference:
        a=r["native"]["expected"]
        yield r["symbol"],chart[r["id"]]["raw"],a,r["grade"],r["native"]["automatic"]["prediction"]["grades"]["dl"]
    legacy=HERE.parent/"20261201_DL短窗上界"
    base=read(legacy/"独立破位源外冷算.json")
    sources={r["prefix"]["sha256"]:r for r in read(legacy/"短窗源外裸图输入.json")}
    for r in base:
        p=r["result"]["prediction"]
        source=sources[p["entry_sha"]]
        yield source["symbol"],source["full"],(p["bar"],p["direction"],p["entry_sha"]),"C","C"


def extract(bars,witness):
    q,cut,e,s=(witness[k] for k in ("q","cut","end","side"))
    u=witness["unit"]
    x=np.asarray([[p[k] for k in ("Open","High","Low","Close")] for p in bars[:e+1]])
    o,h,l,c=x.T
    center=(o[q]+c[q])/2
    paid=(o+c)/2
    coplanar=s*(paid-center)/u
    closes=s*(c-center)/u
    tables=[]
    for start,stop in ((max(0,q-24),q+1),(max(0,q-24),q+8),(q,min(q+24,cut-8)),
                       (max(0,q-8),min(q+24,cut-8)),(q,cut-8),(cut-7,cut),(cut,e+1)):
        p=coplanar[start:stop]
        t=closes[start:stop]
        levels=np.quantile(p,(0,.1,.2,.5,.8,.9,1))
        recovered=(coplanar[cut:]>=levels[1])&(coplanar[cut:]<=levels[-2]) & \
                  (closes[cut:]>=levels[1])&(closes[cut:]<=levels[-2])
        tables.append(dict(span=(start,stop-1),axis=levels.tolist(),
                           close=np.quantile(t,(0,.1,.5,.9,1)).tolist(),
                           actual_coverage=float(np.mean(recovered)),
                           quarter=[bool(x.any()) for x in np.array_split(recovered,3)],
                           longest_paid_run=max((len(t) for t in np.split(np.flatnonzero(recovered),
                                np.where(np.diff(np.flatnonzero(recovered))>1)[0]+1)),default=0)))
    return dict(stable_price=center,unit=u,sections=tables)


def main():
    rows=list(selected())
    upstream.cold.__globals__["weights"]()
    upstream.clock.runtime()
    from 外沿破后重过旧价 import witness
    from v3_entry_events import measure_entry
    for symbol,chart,p,truth,machine in rows:
        t,d,h=p
        bars=chart["bars"][:t+1]
        end=t-int(measure_entry(bars,d)["proposal_bars"])
        recorded=witness(bars,end).get("whole_not_revisited")
        if not recorded:
            continue
        facts=extract(bars,recorded)
        print(symbol,truth,machine,recorded["q"],recorded["cut"],recorded["end"],recorded["side"])
        for z in facts["sections"]:
            print(z["span"],[round(q,2) for q in z["axis"]],
                  f'{z["actual_coverage"]:.2f}',z["quarter"],z["longest_paid_run"])


if __name__=="__main__":
    main()
