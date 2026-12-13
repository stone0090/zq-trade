"""Regrade only candidates with a completed, independently measured departure."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import sys
from unittest.mock import patch

from 同段边界 import new_area, recent_fallbacks

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "20261203_600655复核"
RELEASE = HERE.parent / "20261202_DL正式发布"
sys.path.insert(0, str(PRIOR))
from 对照 import initialize, read


def cold(job):
    chart, before = job["chart"], job["before"]
    at, side, stamp = (before["prediction"][k] for k in ("bar", "direction", "entry_sha"))
    initialize()
    from 完整窗口介入 import trace_window, upstream
    from v3_entry_events import measure_entry
    from v3_entry_benchmark import features
    from scripts.v3_benchmark.modular_v5.facts import plain

    upstream.cold.__globals__["weights"]()
    worker = upstream.clock.runtime()
    from 未完成外沿试探的研究入口 import fixed

    bars = chart["bars"]
    end = at - int(measure_entry(bars[:at + 1], side)["proposal_bars"])
    _, spans, _, _ = worker.ty.engine.observations(chart, at, side)
    proof = new_area(bars, side, at, end, spans["selected_structure"])
    if proof is None or end - proof["start"] + 1 < 10:
        return {"proof": proof, "after": before, "applied": False}
    first = proof["start"]
    enclosing, _ = features(bars[first:end + 1] + [bars[at]], side, None)
    old_features = fixed.joint.case_features
    captures = []

    def scoped(dataset, t, direction, keys):
        result = old_features(dataset, t, direction, keys)
        if result["sha"] != stamp or (t, direction) != (at, side):
            return result
        vector = list(result["vector"])
        for index, key in enumerate(keys):
            if key.startswith(("w32_", "w64_", "w96_")):
                vector[index] = enclosing[key]
        captures.append({k: vector[keys.index(k)] for k in
                         ("v3_count", "w32_count", "w64_count", "w96_count")})
        return {**result, "vector": vector}

    point = at, side, stamp
    with patch.object(fixed.joint, "case_features", scoped):
        fixed_result = trace_window(dict(chart=chart, target=point, reference_window=(first, end)),
                                    "reference")
    if fixed_result["geometry_grade"] != "C" or not captures:
        return plain(dict(proof=proof, after=before, applied=False, fixed=fixed_result, counts=captures))
    with worker.deps.threadpool_limits(limits=1):
        menu = worker.ty.engine.menu(chart)
        qualified = worker.deps.at(worker.ty.bank, chart, menu, (at, side), "C")
        after = worker.rate(chart, worker.ty.sf.rate(chart, qualified))
    pred = after["prediction"]
    if tuple(pred[k] for k in ("bar", "direction", "entry_sha")) != point or pred["grades"]["dl"] != "C":
        return plain(dict(proof=proof, after=before, applied=False, fixed=fixed_result, counts=captures))
    return plain(dict(proof=proof, after=after, applied=True, fixed=fixed_result, counts=captures))


def market_job(chart, before):
    pred = before["prediction"]
    if pred["grades"]["dl"] == "S" and recent_fallbacks(chart["bars"], pred["direction"], pred["bar"]):
        return dict(chart=chart, before=before)
    return None


def fingerprints():
    paths = (Path(__file__), HERE / "同段边界.py", RELEASE / "release.json",
             RELEASE / "GT完整复算验收.json")
    return {str(path): sha256(path.read_bytes()).hexdigest() for path in paths}


def main(role):
    initialize()
    frozen = read(PRIOR / "线上冻结.json")
    if role == "example":
        job = market_job(frozen["snapshot"]["dataset"], frozen["rating"])
        assert job is not None
        print(json.dumps(cold(job),ensure_ascii=False,indent=2),flush=True)
        return

    if role == "validation":
        assert read(HERE / "候选冻结.json") == fingerprints()
        train = read(HERE / "训练验收.json")
        assert train["protected"] and train["code"] == fingerprints()
    from 本轮已验DL基线 import BASE, accepted

    rows, _ = accepted(role)
    current = {}
    selected = {}
    for row in rows:
        ident = row["id"]
        receipt = read(RELEASE / "gt-replays" / f"{ident}.json")["output"]
        assert row["input_sha"] == receipt["input_sha"]
        current[ident] = receipt
        job = market_job(row["dataset"], receipt)
        if job:
            selected[ident] = job
    amended = dict(current)
    changed = 0
    if selected:
        with ProcessPoolExecutor(min(8,len(selected)),mp_context=get_context("spawn")) as pool:
            for ident, evidence in zip(selected,pool.map(cold,selected.values()),strict=True):
                if evidence["applied"]:
                    amended[ident] = evidence["after"]
                    changed += 1
    report = BASE.scope_score(rows,current,amended)
    protected = all(not v["losses"] for v in report.values())
    for tab in report.values():
        tab["gain_count"] = len(tab.pop("gains"))
        tab["loss_count"] = len(tab.pop("losses"))
    print(json.dumps(dict(protected=protected, code=fingerprints(), score=report,
                          sampled=len(rows), checked=len(selected), changed=changed),
                     ensure_ascii=False,indent=2),flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
