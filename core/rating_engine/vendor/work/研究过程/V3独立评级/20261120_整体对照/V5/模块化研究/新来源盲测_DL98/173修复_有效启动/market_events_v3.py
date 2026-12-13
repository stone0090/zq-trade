"""Locate a confirmed break of a tested boundary and track its status at cutoff."""
from dataclasses import asdict, dataclass

import numpy as np

from 已完成摆动归属 import path


@dataclass(frozen=True)
class Break:
    bar: int
    side: str
    first_test: int
    last_test: int
    boundary: float
    return_inside: int | None


def break_at(bars, at, side):
    """Two separated swing tests before the first close through both quotes."""
    sign = 1 if side == 'long' else -1
    if at < 32:
        return None
    h = np.array([sign * bar['High' if sign == 1 else 'Low'] for bar in bars])
    c = np.array([sign * bar['Close'] for bar in bars])
    l = np.array([sign * bar['Low' if sign == 1 else 'High'] for bar in bars])
    previous = np.r_[c[0], c[:-1]]
    tr = np.maximum(h-l, np.maximum(abs(h-previous), abs(l-previous)))
    unit = np.median(tr[at-32:at])
    if unit <= 0 or c[at] <= c[at-1]:
        return None
    _, pivots = path(bars, side, at-1, 1.)
    tests = []
    for k, (turn, confirmed, direction, _) in enumerate(pivots):
        if direction != 1:
            continue
        left = pivots[k-1][0] + 1 if k else 0
        quote_at = left + int(np.argmax(h[left:confirmed+1]))
        tests.append((quote_at, float(h[quote_at])))
    # Match the nearest earlier visit to the boundary of the last confirmed swing.
    if len(tests) < 2:
        return None
    last, quote = tests[-1]
    for earlier, price in reversed(tests[:-1]):
        if earlier < at-90:
            break
        if abs(price-quote) > unit:
            continue
        edge = max(price, quote)
        if c[at] <= edge or np.any(c[last+1:at] > edge):
            continue
        # A full return below the lower test quote cancels this break.
        later = np.flatnonzero(c[at+1:] < min(price, quote))
        return Break(at, side, earlier, last, edge*sign,
                     int(at+1+later[0]) if len(later) else None)
    return None


def choose(bars, candidates, incumbent):
    """Advance only to a surviving independent break or its first qualifying close."""
    events = [event for t, side in sorted(set(candidates))
              if (event := break_at(bars, t, side)) is not None]
    active = [event for event in events if event.return_inside is None]
    if not active:
        return incumbent, {}
    latest_bar = active[-1].bar
    latest = [event for event in active if event.bar == latest_bar]
    if len(latest) != 1:
        return incumbent, {}
    new = latest[0]
    at, side = incumbent
    old = next((event for event in events if (event.bar, event.side) == incumbent), None)
    replaced = (old and old.return_inside is not None and new.first_test > old.return_inside
                and new.side != side)
    # The later same-direction close is continuation if it has never
    # closed back below the pair of tests from the qualifying break.
    first = bars[new.bar]
    following = bars[new.bar+1:at+1]
    contained = all(b['High'] <= first['High'] and b['Low'] >= first['Low'] for b in following)
    continuation = (old is None and side == new.side and new.bar < at <= new.bar+2
                    and contained)
    if replaced or continuation:
        return (new.bar, new.side), {'old': asdict(old) if old else None, 'new': asdict(new)}
    return incumbent, {}
