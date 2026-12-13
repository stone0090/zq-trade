"""Separate an advancing contour from a late move that has already settled."""
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "末端逐层推进未回肩/规则.py"
MODEL = HERE.parents[2] / "模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py"
baseline = runpy.run_path(str(BASE))
fit = runpy.run_path(str(MODEL))["model"]
DEPENDENCIES = [BASE, MODEL, *baseline["DEPENDENCIES"]]
INCUMBENT = "A"


def nominate(market, prediction, reading):
    evidence = baseline["nominate"](market, prediction, reading)
    if not evidence.get("proposal"):
        return evidence
    sign = 1 if prediction["direction"] == "long" else -1
    bars = [{"Open": sign * bar["Open"], "Close": sign * bar["Close"]}
            for bar in market["bars"][:prediction["bar"] + 1]]
    earlier, _, recent, terminal = evidence["tail"]
    end = terminal[1]
    complete = fit(bars, [earlier[0], end], "long")
    nearby = fit(bars, [recent[0], end], "long")
    advancing = all(result and result["stage"] == "pushing" and result["right"] is None
                    for result in (complete, nearby))
    return {**evidence, "complete_advance": complete, "nearby_advance": nearby,
            "proposal": "B" if advancing else None}
