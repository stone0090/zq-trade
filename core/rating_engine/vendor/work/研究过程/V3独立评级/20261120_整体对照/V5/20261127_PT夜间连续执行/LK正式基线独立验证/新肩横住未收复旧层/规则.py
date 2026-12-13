"""Confirm whether a late held shelf has recovered the earlier price layer."""
from math import ceil, sqrt
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "末端逐层推进未回肩/规则.py"
FIT = HERE.parent / "分段与末段都未横住/规则.py"
advance = runpy.run_path(str(BASE))
settling = runpy.run_path(str(FIT))
DEPENDENCIES = [BASE, FIT, *settling["DEPENDENCIES"][1:]]
INCUMBENT = "A"


def nominate(market, prediction, reading):
    transition = advance["nominate"](market, prediction, reading)
    if not transition.get("proposal"):
        return transition

    start, end = transition["span"]
    bars = market["bars"][:prediction["bar"] + 1]
    levels = advance["segments"](bars, (start, end))["segments"]
    sign = 1 if prediction["direction"] == "long" else -1
    signed = [{"Open": sign * bar["Open"], "Close": sign * bar["Close"]} for bar in bars]
    fit = settling["fit"](signed, [transition["tail"][0][0], end], "long")
    if not fit or fit["stage"] != "held":
        return {**transition, "proposal": None, "stage": fit}

    # The late shelf must overlap the old traded area without reaching its
    # median. A totally separated area is a different, unproven failure.
    right_edge = transition["tail_bands"][-1][2]
    min_stay = ceil(sqrt(end - start + 1))
    levels_missing_recovery = []
    for a, b in levels[:-4]:
        if b - a + 1 < min_stay:
            continue
        values = [(bar["Open"] + bar["Close"]) / 2 for bar in signed[a:b + 1]]
        low, middle = np.quantile(values, [.25, .5]).tolist()
        if low <= right_edge < middle:
            levels_missing_recovery.append(dict(span=[a, b], lower=low, center=middle))
    return {**transition, "stage": fit, "old_layers": levels_missing_recovery,
            "proposal": "B" if levels_missing_recovery else None}
