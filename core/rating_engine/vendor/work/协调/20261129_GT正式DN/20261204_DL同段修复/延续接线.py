"""Apply the audited continuing-departure check after the current DL guard."""
from functools import lru_cache
from pathlib import Path
from core.rating_engine.manifest import matches_source_sha


def install(runtime):
    module = Path(__file__).with_name("延续跌离.py")
    if not matches_source_sha(module, "105d3d95079911ec807d9437e610777955b9707443d931d1036fdae05cca8e21"):
        raise ValueError("DL 延续跌离规则摘要不一致")
    from 延续跌离 import run, screen

    globals_ = runtime["rate"].__globals__
    load_previous = globals_["load_candidate"]

    @lru_cache(maxsize=1)
    def load():
        rate_previous, digest = load_previous()

        def rate(job):
            report = rate_previous(job)
            chart, before = job["chart"], report["new"]
            boundary = screen(chart, before)
            if boundary is None:
                return report
            revised = run(chart, before, boundary, initialized=True)
            if revised["applied"]:
                return {**report, "new": revised["after"]}
            return report

        return rate, digest

    globals_["load_candidate"] = load
