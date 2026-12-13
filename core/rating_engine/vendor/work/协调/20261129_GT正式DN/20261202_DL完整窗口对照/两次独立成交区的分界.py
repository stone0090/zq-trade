"""Test whether traded central congestion relocates even when old wicks overlap."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
from sklearn.isotonic import IsotonicRegression

from 多切点整理归属 import datasets, fit, probes
from 多切点真实自动候选 import supplementary
from 同段先后足长真实入参 import cases
from 窗口对照输入 import source_rows
from 同段归属区间监督 import SOURCES
from 独立根数回归留出 import split
from 旧突破候选回归验收 import read, write
from v3_entry_events import measure_entry

HERE = Path(__file__).resolve().parent
STUDY = HERE / "两次独立成交区留出.json"


def bands(values, sign):
    per_block = np.quantile(np.stack(np.array_split(sign * values, 3)), (.2, .5, .8), axis=1)
    low, center, high = per_block
    return float(max(low)), float(min(high)), float(np.median(center)), float(max(high))


def uniform_blocks(values):
    size = len(values)//3
    return values[-3*size:]


def changes(bars, end):
    begin = max(0, end - 165)
    frame = np.array([[row[k] for k in ("Open", "Close", "High", "Low")]
                      for row in bars[begin:end+1]], dtype=float)
    if len(frame) < 100:
        return ()
    o, c, hi, lo = frame.T
    u = np.median((hi-lo)[-90:])
    if u <= 0:
        return ()
    # Use quantized price differences so a change in denomination has no effect.
    o = np.round((o-c[-1])/u, 9)
    c = np.round((c-c[-1])/u, 9)
    paid = (o+c)/2
    out = []
    for t in range(max(36,len(frame)-130), len(frame)-18):
        right = uniform_blocks(paid[t+3:])
        for sign in (-1,1):
            inner = np.minimum(sign*o[t+2:], sign*c[t+2:])
            actual = sign*c[t+2:]
            new_lower, new_upper, new_center, _ = bands(right,sign)
            for width in (24,36):
                old_lower, old_upper, old_center, rail = bands(paid[t-width:t],sign)
                before = sign*paid[t-width:t]
                last_old = float(np.max(sign*paid[t-5:t]))
                earliest_new = float(np.min(sign*paid[t+3:t+9]))
                filled = float(np.mean(inner>=rail))
                wrong = actual<rail
                retry = bool(np.any(wrong[:-1]&wrong[1:]))
                settlement = min(old_upper-old_lower,new_upper-new_lower)
                travel = earliest_new-last_old
                gain = new_center-old_center
                beyond = float(np.quantile(inner,.1)-rail)
                shape = (travel,gain,beyond,settlement,filled,float(not retry))
                out.append((t+begin,sign,width,rail,shape))
    return out


def probe(chart, point, cuts):
    at, side = point[:2]
    bars = chart["bars"][:at+1]
    end = at - int(measure_entry(bars,side)["proposal_bars"])
    shifts = changes(bars,end)
    evidence = []
    for q in cuts:
        values = []
        for width in (24,36):
            for relation in (1,-1):
                sign = relation*(1 if side=="long" else -1)
                for window in (16,48,100):
                    matches = [(t,shape) for t,d,w,_,shape in shifts
                               if w==width and d==sign and q <= t < q+window]
                    if not matches:
                        values.extend([0.] * 7)
                        continue
                    strength = lambda x: min(x[1][:4]) + x[1][4] + x[1][5]
                    t, s = max(matches, key=strength)
                    values.extend([(t-q)/90.,*np.clip(s,-16,16)])
        evidence.append(values)
    return np.asarray(evidence)


def matrix(record, books):
    p = probe(books[record["id"]],record["point"],record["cuts"])
    return record | dict(existing=record["matrix"], shift=p,
                         both=np.column_stack((record["matrix"],p)))


def get_fresh(known):
    for d in SOURCES:
        file = d / ("起点区间人工参考.json" if (d / "起点区间人工参考.json").exists()
                    else "人工逐例参考.json")
        ref = {r["id"]:r for r in read(file)["rows"]}
        for r in read(d / "行情输入.json"):
            identity = r["prefix"]["sha256"]
            c = r["prefix"]["dataset"]
            a = ref[identity]
            if a["grade"] == "U" or identity in known:
                continue
            k = probes(c,a["point"])
            if k is not None:
                yield matrix(a | k | dict(market=r["market"],group=r["market"]+"/"+r["symbol"],
                                          role=d.name),{identity:c})


def main():
    original, past, paired = datasets()
    books = {r["id"]:r["chart"] for r in source_rows()}
    books.update({r["id"]:r["chart"] for r in supplementary().values()})
    books.update({r["id"]:r["chart"] for r in cases()})
    train, independent, control = [list(matrix(r,books) for r in group)
                                    for group in (original,past,paired)]
    independent.extend(get_fresh({r["id"] for r in independent}))
    print("formed",len(train),len(independent),len(control),flush=True)
    report = defaultdict(Counter)
    ledger = []
    for scope, test, hold in split(train, independent):
        use = [r for r in train if r["group"] not in hold]
        extra = [r for r in control if r["group"] in hold] if scope.startswith("held") else []
        for key in ("existing","shift","both"):
            m = fit([r | dict(matrix=r[key]) for r in use],"multiple_cuts")
            stats = report[scope+"/"+key]
            pairs = defaultdict(dict)
            for r in test+extra:
                a = m.predict_proba(r[key])[:,1]
                p = IsotonicRegression(y_min=0,y_max=1).fit_transform(r["cuts"],a)
                value = float(p[r["cuts"].index(r["q"])])
                if "length" in r:
                    pairs[r["source"]][r["length"]] = value
                    continue
                stats.update(n=1,hit=(value>=.5)==(r["grade"]=="S"))
                ledger.append({k:r[k] for k in ("id","symbol","market","role","grade","point")}
                              | dict(fold=scope,arm=key,p=value))
            for a in pairs.values():
                stats.update(pairs=1,both=a[78]<.5<=a[102],ordered=a[78]<a[102])
    write(STUDY,dict(report=report,ledger=ledger,code=sha256(Path(__file__).read_bytes()).hexdigest()))
    print({k:dict(v) for k,v in report.items()},flush=True)


if __name__=="__main__":
    main()
