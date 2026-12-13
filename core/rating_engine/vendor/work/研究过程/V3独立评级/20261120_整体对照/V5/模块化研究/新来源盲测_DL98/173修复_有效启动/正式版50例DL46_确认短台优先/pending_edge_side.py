"""Resolve a pending, disputed terminal setup using the accepted price range."""
from collections import Counter
from statistics import median


def choose(bars, ballots, incumbent, grade):
    end, current = incumbent
    if end != len(bars) - 1 or grade != 'C' or len(bars) < 45:
        return incumbent, {}
    alternate = 'short' if current == 'long' else 'long'
    counts = Counter(map(tuple, ballots.values()))
    if counts[incumbent] < 3 or (end, alternate) not in counts:
        return incumbent, {}
    recent = bars[-45:]
    unit = median(bar['High'] - bar['Low'] for bar in recent[-32:])
    high, low = max(b['High'] for b in recent), min(b['Low'] for b in recent)
    if unit <= 0 or high == low:
        return incumbent, {}
    close = bars[end]['Close']
    outer, inner = (close - low, high - close) if alternate == 'short' else (high - close, close - low)
    # A minor counter-move at the far side of the established range
    # cannot make the more distant edge the pending evaluation.
    if outer > 2 * unit or outer * 4 > high - low or inner < 3 * unit:
        return incumbent, {}
    return (end, alternate), {'outer_distance': outer / unit, 'opposite_distance': inner / unit}
