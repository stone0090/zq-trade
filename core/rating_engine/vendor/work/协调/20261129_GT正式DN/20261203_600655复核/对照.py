"""Trace the exact saved market prefix through the published DL evidence."""
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIVE = ROOT / "20261202_DL正式发布"

def read(path):
    return json.loads(path.read_bytes())

def initialize():
    src = runpy.run_path(str(LIVE / "rating_worker.py"))
    for p, f in (("LK前置门禁上线验收.json", "retained_gate_family.py"),
                 ("收线前缀上线验收.json", "quote_prefix.py")):
        adapter = LIVE / f
        assert src["sha"](adapter) == read(LIVE / p)["adapter"]
        runpy.run_path(str(adapter))["install"](src)
    return src["load_candidate"]()

def trace(case):
    raw, digest = initialize()
    from 截窗左缘前真实独立换层 import unbound, values
    from 回访之间有独立实体换区 import confirm
    from 跨期回访间另有完整运行 import components
    from 成交往返与旧窗可信边界候选 import measure_at
    from scripts.v3_benchmark.modular_v5.contracts import Context
    from scripts.v3_benchmark.modular_v5.facts import plain

    row = read(HERE / ("线上冻结.json" if case == "live" else "历史专题冻结.json"))
    snap = row["snapshot"] if case == "live" else row
    chart = snap["dataset"]
    if case == "live":
        prediction = row["rating"]["prediction"]
        t, side = prediction["bar"], prediction["direction"]
    else:
        t, side = len(chart["bars"]) - 1, "short"
    prefix = Context.freeze(chart, t, side).dataset
    h = digest(prefix)
    assert case != "live" or h == prediction["entry_sha"]
    w, env, native, grade = components()
    g = grade.__globals__
    bars = prefix["bars"]
    geometry = g["evidence"](bars, side, g["saved_heads"]())
    witness = confirm(bars, side, geometry) if geometry["supported"] else None
    known, flags = grade(bars, side, "C", g["saved_heads"]())
    measured = measure_at(chart,(t,side,h))
    counts = values(measured["features"],measured["keys"])
    with w.deps.threadpool_limits(limits=1):
        ctx, spans, _, price = w.ty.engine.observations(chart,t,side)
        menu = w.ty.engine.menu(chart)
        fixed = w.deps.at(w.ty.bank,chart,menu,(t,side))
        if case == "live":
            forced = w.deps.at(w.ty.bank,chart,menu,(t,side),"C")
            downstream = w.rate(chart,w.ty.sf.rate(chart,forced))
    result = plain(dict(at=t+1, end=bars[-1]["time"], side=side, spans=spans, counts=counts,
        price=price.facts, geometry=geometry, witness=witness, early={k:measured[k] for k in
        ("stage","old_prob","new_prob","combined")}, fixed=fixed,
        late_from_c=known, flags=flags, fallback_to_first=unbound(counts,t)))
    if case == "live":
        result["actual_saved"] = prediction
        result["same_point_forced_c"] = plain(downstream)
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)

if __name__ == "__main__":
    trace(sys.argv[1])
