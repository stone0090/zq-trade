"""Require enough closed candles before sending an inherited candidate to DL."""
from functools import lru_cache
import sys

FIRST_MEASURABLE = 97


def install(runtime):
    namespace = runtime["load_candidate"].__wrapped__.__globals__
    load = namespace["prior_runtime"]

    @lru_cache(maxsize=1)
    def prior():
        worker = load()
        chart_rater = sys.modules["纯行情整链"]
        measured = chart_rater.measured

        def eligible_market_clock(dataset, menu, *args):
            tail = measured(dataset, menu, *args)
            keys = [key for key in ("point162", "point171") if tail[key][0] < FIRST_MEASURABLE]
            if not keys:
                return tail
            fallback = next((tuple(menu["coords"][i][:2]) for i in menu["order"]
                             if menu["coords"][i][0] >= FIRST_MEASURABLE), None)
            if fallback is None:
                raise ValueError("冻结行情没有达到 98 根的可评收线")
            print("收线前缀不足 98 根，使用原候选排序中可评收线", keys, file=sys.stderr, flush=True)
            return {**tail, **dict.fromkeys(keys, fallback)}

        chart_rater.measured = eligible_market_clock
        return worker

    namespace["prior_runtime"] = prior
