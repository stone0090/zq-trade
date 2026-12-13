"""Identify a prior confirmed break that the selected continuation did not reset."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np

from 本轮已验DL基线 import accepted, result
from 历史首破人工与自动验收 import RAW, RESULT
from 收线右侧时间对照 import inputs as established
from 旧突破候选回归验收 import read, write

HERE = Path(__file__).resolve().parent
PRECHECK = HERE / "首收后已实际推进预检.json"


def first_paid(chart, point):
    at, side = point[:2]
    if side not in ("long", "short") or at < 98:
        return None
    sign = 1 if side == "long" else -1
    o, c, high, low = np.asarray([[bar[k] for k in ("Open", "Close", "High", "Low")]
                                 for bar in chart["bars"][:at + 1]], dtype=float).T
    scale = np.median(high[at-90:at] - low[at-90:at])
    if not np.isfinite(scale) or scale <= 0:
        return None
    outward, inward = (high, low) if sign == 1 else (low, high)
    o, c, outward, inward = (np.round(sign * (a - c[at]) / scale, 9)
                              for a in (o, c, outward, inward))
    mid = (o + c) / 2
    if c[at] <= o[at]:
        return None
    for t in range(at - 8, at):
        rail = np.max(outward[t - 90:t])
        if not (o[t] <= rail < c[t] < c[at] and c[t - 1] <= rail):
            continue
        # A repeated test must include actual trades near the edge and a
        # subsequent retreat between the two visits.
        pressure = np.flatnonzero((outward[t - 64:t] >= rail - 1.5) &
                                  (c[t - 64:t] >= rail - 2))
        ids = pressure + t - 64
        paired = []
        for a, b in zip(ids, ids[1:]):
            if b - a >= 3 and np.min(c[a + 1:b]) <= rail - 2:
                paired.append((int(a), int(b)))
        if not paired:
            continue
        # A separate launch after an unextended first test is still possible.
        # Require an advance already visible before the later chosen candle.
        if not np.any(c[t + 1:at] > c[t]):
            continue
        # A momentary test may revisit the boundary. A full move back
        # through the launch range, or a return accepted on successive
        # bars, means the later break needs its own structure decision.
        later = slice(t + 1, at + 1)
        if not np.all(inward[later] >= inward[t]):
            continue
        returned = (mid[later] <= rail) & (c[later] <= rail)
        if np.any(returned[:-1] & returned[1:]) or np.any(c[later] < o[t] - 1):
            continue
        return dict(at=t, side=side, tests=paired, retested=np.flatnonzero(returned).size > 0,
                    bounds=[int(t), int(at)], edge=float(rail), unit=float(scale))
    return None


def sources():
    dev, old = accepted("development")
    for r in dev:
        expectation = next(cell for cell in r["reference"]["cells"] if cell["dim"] == "dl")
        yield dict(scope="development", chart=r["dataset"], source=r["input_sha"], id=r["id"],
                   point=result(old[r["id"]]), reference=(expectation["at"], expectation["side"],
                   None, expectation["reference"]))
    for r in established():
        if r["scope"] == "development":
            continue
        yield dict(scope="prior_independent", chart=r["chart"], source=r["source"], id=r["id"],
                   point=r["old"], reference=r["label"])
    raw = {r["prefix"]["sha256"]: r["prefix"]["dataset"] for r in read(RAW)}
    for r in read(RESULT)["records"]:
        yield dict(scope="historical", chart=raw[r["source"]], source=r["source"], id=r["source"],
                   point=r["automatic"], reference=r.get("reference"))


def main():
    counts = defaultdict(Counter)
    results = []
    for r in sources():
        chart, old, ref = r["chart"], r["point"], r["reference"]
        stats = counts[r["scope"]]
        stats["total"] += 1
        proof = first_paid(chart, old)
        if proof is None:
            continue
        expected = tuple(ref[:2]) if ref else None
        new = (proof["at"], proof["side"])
        p = tuple(old[:2])
        stats.update(selected=1, known=bool(ref), gain=new==expected!=p,
                     loss=p==expected!=new, still_wrong=bool(ref and expected not in (new,p)))
        print(r["scope"], chart["symbol"], p, new, expected, flush=True)
        results.append(dict(scope=r["scope"], symbol=chart["symbol"], source=r["source"],
                            old=p, target=expected, proof=proof))
    write(PRECHECK, dict(counts=counts, rows=results, rule=sha256(Path(__file__).read_bytes()).hexdigest()))
    print({k:dict(v) for k,v in counts.items()}, flush=True)


if __name__ == "__main__":
    main()
