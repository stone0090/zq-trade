"""Opt-in shadow review. No production registration or alert permissions."""
from datetime import date, datetime, timedelta

from core.opportunity_horizon import classify

FULL_DAY = {"CN": 4, "HK": 6, "US": 7}


def estimate_future_hourly_bars(market, cutoff_dt, calendar=None, horizon_days=14):
    """Market-local dates after cutoff. Hook(market, date) returns bars or None.

    Zero means closed/suspended. Partial sessions supply their actual bar count.
    """
    market = str(market).upper()
    if market not in FULL_DAY or not callable(calendar) or not isinstance(cutoff_dt, date):
        return None
    if type(horizon_days) is not int or horizon_days < 0:
        return None
    start = cutoff_dt.date() if isinstance(cutoff_dt, datetime) else cutoff_dt
    total = 0
    for offset in range(1, horizon_days + 1):
        try:
            bars = calendar(market, start + timedelta(days=offset))
        except LookupError:
            return None
        if type(bars) is not int or not 0 <= bars <= FULL_DAY[market]:
            return None
        total += bars
    return total


def classify_attention_v5(evidence, calendar=None):
    """Flat v4 grades plus same-structure evidence and optional original card."""
    e = evidence or {}
    horizon, reason = classify(e, e.get("card"))
    future = estimate_future_hourly_bars(e.get("market"), e.get("cutoff_dt"), calendar)
    n, rounds = e.get("n"), e.get("clean_pt_rounds")
    mature = e.get("dl_grade") == "S" and e.get("pt_grade") == "C"
    residual = e.get("excessive_release")
    sf, lk = e.get("sf_grade"), e.get("lk_grade")
    missing = (future is None or type(rounds) is not int or rounds < 0
               or type(residual) is not bool or sf not in ("1st", "2nd", "3rd")
               or lk not in ("S", "A", "B", "C")
               or (not mature and (type(n) is not int or n < 0))
               or (mature and (type(e.get("structure_broken")) is not bool
                               or type(e.get("waiting_third")) is not bool)))
    if (horizon == "other" and not missing and rounds >= 2 and lk != "C"
            and sf != "3rd" and not residual):
        if mature:
            if not e["structure_broken"] and e["waiting_third"]:
                horizon, reason = "fortnight", "成熟平台等待第三轮独立测试"
        elif 50 <= n < 90 and n + future >= 90:
            horizon, reason = "fortnight", "发育中结构可在两周内达到90根"
    return dict(horizon=horizon, reason=reason, insufficient_evidence=missing,
                future_14d_hours=future, trade_eligible=False, notification_eligible=False)
