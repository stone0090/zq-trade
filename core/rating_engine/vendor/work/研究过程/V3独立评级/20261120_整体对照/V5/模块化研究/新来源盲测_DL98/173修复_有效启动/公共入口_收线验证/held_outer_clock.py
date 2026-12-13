"""Reuse the first held outer break when the incumbent is only its expansion."""
from statistics import median

from swing_break_retest import break_at


def choose(bars, points, incumbent):
    t, side = incumbent
    if t < 57:
        return incumbent, {}
    sign = 1 if side == 'long' else -1
    high, low = ('High', 'Low') if sign == 1 else ('Low', 'High')
    close = [sign * bar['Close'] for bar in bars]
    unit = median(bar['High'] - bar['Low'] for bar in bars[t-32:t])
    if close[t] <= sign * bars[t]['Open'] or close[t]-close[t-1] < .75*unit:
        return incumbent, {}
    outer_at_incumbent = break_at(bars, t, side)
    for a in sorted(k for k, s in points if s == side and 55 <= k <= t-2):
        if close[t] <= max(close[a:t]):
            continue
        out = break_at(bars, a, side)
        if out is None:
            continue
        outer = sign * out.boundary
        if outer_at_incumbent and outer_at_incumbent.pivot < a and sign * outer_at_incumbent.boundary > outer:
            continue
        if any(sign * bars[k][high] < outer for k in range(a+1, t)):
            continue
        tests = [k for k in range(a+1, t) if sign * bars[k][low] <= outer]
        if tests:
            return (a, side), {'outer':out.boundary, 'prior_pivot':out.pivot, 'retests':tests}
    return incumbent, {}
