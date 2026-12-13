"""Apply the same confirmed DL scope after every standard S promotion."""
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def rerate(chart, rating, proof):
    from 完整窗口介入 import upstream
    from scripts.v3_benchmark.modular_v5.facts import plain

    p = rating["prediction"]
    at, side = p["bar"], p["direction"]
    assert 0 <= proof["start"] <= proof["end"] < at
    assert proof["end"] - proof["start"] + 1 < 90
    w = upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        menu = w.ty.engine.menu(chart)
        fixed = w.deps.at(w.ty.bank, chart, menu, (at,side), "C")
        scored = plain(w.rate(chart, w.ty.sf.rate(chart,fixed)))
    new = scored["prediction"]
    assert all(new[k]==p[k] for k in ("bar","direction","entry_sha"))
    assert new["grades"]["dl"]=="C"
    assert all(new["grades"][k]=="不适用" for k in ("pt","lk","sf","ty","dn"))
    return scored


def install(runtime):
    sys.path.insert(0, str(HERE))
    from 归属 import commitment
    from 结构验证 import gaps
    from 复核 import inspect_structure

    def boundary(chart, result):
        prediction = result["prediction"]
        if prediction["grades"]["dl"] != "S":
            return None
        facts = inspect_structure(chart, prediction)
        facts["gaps"] = gaps(chart["bars"][:facts["at"]+1], facts["end"])
        return commitment(facts)

    namespace = runtime["rate"].__globals__
    current = namespace["load_candidate"]

    @lru_cache(maxsize=1)
    def load():
        rate, digest = current()

        def evaluate(job):
            old = rate(job)
            chart, result = job["chart"], old["new"]
            proof = boundary(chart, result)
            return {**old,"new":rerate(chart,result,proof)} if proof else old

        return evaluate, digest

    namespace["load_candidate"] = load
