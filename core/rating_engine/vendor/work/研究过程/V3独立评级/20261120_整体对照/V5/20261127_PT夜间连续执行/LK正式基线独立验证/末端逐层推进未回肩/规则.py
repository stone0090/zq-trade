"""Measure consecutive advancing price layers and check for an earlier shared shoulder."""
from core.rating_engine.paths import REPO_ROOT
from pathlib import Path
import runpy
import sys

import numpy as np

PARTITION = Path(__file__).resolve().parents[3] / "模块化研究/LK尾部实体集中段独立定位/实体中点分段.py"
sys.path.insert(0, str(REPO_ROOT))
segments = runpy.run_path(str(PARTITION))["segments"]
DEPENDENCIES = [PARTITION]
INCUMBENT = "A"


def nominate(market, prediction, reading):
    trace = reading["stages"][-1]["trace"]
    if trace["sha"] != prediction["entry_sha"]:
        return dict(status="window_not_aligned")

    observation = reading["observed"]
    if observation:
        span = observation["span"]
    else:
        windows = reading["balance_windows"]
        span = windows.get("balance_envelope_64")
        if not span or span != windows.get("balance_envelope_96") or span[1] - span[0] + 1 < 90:
            return dict(status="no_consistent_fallback_window")
    if not 0 <= span[0] < span[1] <= prediction["bar"]:
        return dict(status="invalid_window")

    bars = market["bars"]
    levels = segments(bars, span)["segments"]
    if len(levels) < 4:
        return dict(status="insufficient_price_layers")
    direction = 1 if prediction["direction"] == "long" else -1
    bands = []
    for start, stop in levels:
        mids = [direction * (row["Open"] + row["Close"]) / 2 for row in bars[start:stop + 1]]
        bands.append(np.quantile(mids, [.25, .50, .75]).tolist())

    # Three successive transitions distinguish serial advance from a dip and
    # recovery. An earlier range containing the terminal center can establish
    # that both sides nevertheless trade the same shoulder.
    tail = bands[-4:]
    ordered = all(all(a < b for a, b in zip(before, after)) for before, after in zip(tail, tail[1:]))
    low, center, high = tail[-1]
    older = [levels[index] for index, (a, mid, b) in enumerate(bands[:-4])
             if a <= center <= b and low <= mid <= high]
    return dict(status="measured", span=span, tail=levels[-4:], tail_bands=tail,
                earlier_same_layer=older, proposal="B" if ordered and not older else None)
