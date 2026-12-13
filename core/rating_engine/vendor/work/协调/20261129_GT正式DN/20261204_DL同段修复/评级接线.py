"""Bind the frozen DL window repair to the published automatic market entry."""
from functools import lru_cache
from pathlib import Path
import runpy
import sys


def install(runtime):
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    candidate = runpy.run_path(str(root / "试算.py"))
    cold = candidate["cold"]
    cold.__globals__["initialize"] = lambda: None
    qualified = candidate["market_job"]
    globals_ = runtime["rate"].__globals__
    load_current = globals_["load_candidate"]

    @lru_cache(maxsize=1)
    def load():
        base, digest = load_current()

        def rate(job):
            report = base(job)
            current = qualified(job["chart"], report["new"])
            if current is None:
                return report
            update = cold(current)
            if not update["applied"]:
                return report
            return {**report, "new": update["after"]}

        return rate, digest

    globals_["load_candidate"] = load
