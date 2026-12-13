"""Exchange capacity, optionally restricted by point-in-time security evidence."""
from collections.abc import Callable, Mapping
from datetime import date

import pandas as pd

from core.attention_v5 import FULL_DAY
from core.data import market_clock


def make_hourly_calendar(*, symbol=None, as_of=None, security_status=None) -> Callable[[str, date], int | None]:
    """Inject (symbol, day, as_of) callback or date-keyed mapping.

    Without an overlay only exchange hours are estimated. Missing overlay
    entries mean unknown. Partial sessions require confirmed active_minutes.
    """
    def capacity(market, day):
        code = str(market).upper()
        if code not in FULL_DAY or type(day) is not date:
            return None
        if day.weekday() >= 5:
            return 0
        try:
            cal = market_clock.calendar(code.lower(), day.year)
            key = day.isoformat()
            if not cal.is_session(key):
                return 0
            duration = cal.session_close(key) - cal.session_open(key)
            start, end = cal.session_break_start(key), cal.session_break_end(key)
            if pd.isna(start) != pd.isna(end):
                return None
            if not pd.isna(start):
                duration -= end - start
            minutes = int(duration.total_seconds() // 60)
            if security_status is not None:
                state = (security_status(symbol, day, as_of) if callable(security_status)
                         else security_status.get(day, security_status.get(key)))
                if isinstance(state, Mapping):
                    if state.get("conflict"):
                        return None
                    active = state.get("active_minutes")
                    state = state.get("status", state.get("state"))
                    if state == "partial":
                        if type(active) is not int or not 0 <= active <= minutes:
                            return None
                        minutes = active
                        state = "normal"
                if state in ("suspended", "full_day_suspended"):
                    return 0
                if state not in ("normal", "trading", "open"):
                    return None
            return min(FULL_DAY[code], (minutes + 59) // 60)
        except (LookupError, ValueError, TypeError, OverflowError):
            return None

    return capacity
