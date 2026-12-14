"""Replay in signed price coordinates so resistance and support share one path."""

from collections import deque
from math import fsum


def window_profile(bars, start, end):
    indices = range(start, end + 1)
    high = max(indices, key=lambda i: bars[i]["high"])
    low = min(indices, key=lambda i: bars[i]["low"])
    profile = dict(start=start, end=end, count=len(indices),
                   high=bars[high]["high"], high_index=high,
                   low=bars[low]["low"], low_index=low)
    ranges = deque(maxlen=14)
    atr = {}
    for i in indices:
        bar = bars[i]
        previous = bars[i - 1]["close"] if i > start else bar["open"]
        ranges.append(max(bar["high"], previous) - min(bar["low"], previous))
        atr[i] = fsum(ranges) / len(ranges)
    return profile, atr


def replay(bars, start, cutoff, atr, band, direction):
    sign = 1 if direction == "long" else -1
    near, far = sorted((sign * band["lower"], sign * band["upper"]))
    center = sign * band["center"]
    touches, departures, rounds = [], [], []
    wicks, crossings, gap_breaks, breaks = [], [], [], []
    pending = []
    breach = None
    approach = sign * bars[start]["open"] < near
    can_touch = approach
    last_departure = None

    for i in range(start, cutoff + 1):
        bar = bars[i]
        extreme = sign * bar["high" if sign == 1 else "low"]
        opening, close = sign * bar["open"], sign * bar["close"]
        if extreme < near:
            if center - close >= atr[i]:
                departures.append(dict(index=i, atr=atr[i], distance=center - close))
                if breach is not None:
                    breaks.append(dict(cross=breach, departure=i))
                elif pending:
                    rounds.append(dict(touches=pending, departure=i,
                                       previous_departure=last_departure, arrival=pending[0]))
                last_departure = i
                pending, breach = [], None
                approach = can_touch = True
            # A shallow retreat preserves an active group but cannot rearm it.
            continue

        # A return from beyond the band cannot establish an outward approach.
        if opening > center or close > center:
            can_touch = False
        if extreme > far and max(opening, close) <= far:
            wicks.append(i)
        if approach and close > far:
            # Check the prior side before consuming a gap beyond the far edge.
            if opening > far:
                gap_breaks.append(i)
            else:
                crossings.append(i)
            if breach is None:
                breach = i
        elif can_touch and breach is None and extreme <= far and close < center:
            touches.append(i)
            pending.append(i)
        if opening > far or close > far:
            approach = False

    recovery = [] if breach is not None or not breaks else [
        item for item in rounds if item["arrival"] > breaks[-1]["departure"]
    ]
    return dict(band, touches=touches, departures=departures, rounds=rounds,
                round_count=len(rounds), wick_crossings=wicks, body_crossings=crossings,
                gap_breaks=gap_breaks, confirmed_breaks=breaks, pending_break=breach,
                pending_touches=pending,
                recovery_rounds=recovery, recovery_count=len(recovery),
                recovery_sufficient=len(recovery) >= 2)
