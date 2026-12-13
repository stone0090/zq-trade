"""Retain a confirmed area boundary while the former trading centre stays lost."""
from statistics import median
from unittest.mock import patch

import 试算 as trial
from 同段边界 import new_area, recent_fallbacks


def retained_boundary(bars, side, at):
    from v3_entry_benchmark import features
    from v3_entry_events import measure_entry

    counts, _ = features(bars[:at + 1], side, None)
    if not (0 < counts["w32_count"] < 90 and 0 < counts["w64_count"] < 90
            and counts["w96_count"] == at):
        return None
    sign = 1 if side == "long" else -1
    midpoints = [sign * (bar["Open"] + bar["Close"]) / 2 for bar in bars[:at + 1]]
    recent_close = median(sign * bar["Close"] for bar in bars[at - 7:at + 1])
    # Treat a confirmed departure like any other historical boundary. It may
    # remain valid on a later bar within the new zone without another breakout.
    for earlier in range(at - 1, max(120, at - 89) - 1, -1):
        if not recent_fallbacks(bars, side, earlier):
            continue
        prior_end = earlier - int(measure_entry(bars[:earlier + 1], side)["proposal_bars"])
        prior = new_area(bars, side, earlier, prior_end, (0, earlier))
        if prior is None or at - prior["start"] >= 90:
            continue
        if (min(midpoints[prior_end + 1:]) > sign * prior["old_center"]
                and recent_close > sign * prior["old_wick"]):
            return {**prior, "retained_departure": earlier}
    return None


def screen(chart, before):
    pred = before["prediction"]
    if pred["grades"]["dl"] == "S":
        return retained_boundary(chart["bars"], pred["direction"], pred["bar"])
    return None


def run(chart, before, boundary, *, initialized=False):
    if not initialized:
        trial.initialize()
    import 完整窗口介入 as intervention

    original_trace = intervention.trace_window
    at = before["prediction"]["bar"]
    visible = chart["bars"][:at + 1]

    def retained(bars, side, at, end, parent):
        if parent is None or parent[1] - parent[0] + 1 >= 90:
            return None
        return {**boundary, "end": end}

    def trace_in_area(row, arm):
        from 未完成外沿试探的研究入口 import grade_at

        globals_ = grade_at.__globals__
        original_evidence = globals_["evidence"]

        def same_area_evidence(bars, side, heads):
            if (side == before["prediction"]["direction"] and bars == visible
                    and row["reference_window"][1] - boundary["start"] + 1 < 90):
                # Even the earliest supported boundary leaves fewer than 90
                # candles. The late wide-window signal cannot restore DL.
                return {"supported": False}
            return original_evidence(bars, side, heads)

        with patch.dict(globals_, evidence=same_area_evidence):
            return original_trace(row, arm)

    with patch.multiple(trial, new_area=retained, initialize=lambda: None):
        with patch.object(intervention, "trace_window", trace_in_area):
            return trial.cold(dict(chart=chart, before=before))
