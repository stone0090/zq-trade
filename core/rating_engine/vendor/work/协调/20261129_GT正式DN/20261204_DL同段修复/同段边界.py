"""Detect a completed departure and a failed return before shortening DL."""
from statistics import median


def recent_fallbacks(bars, side, at):
    from v3_entry_benchmark import features

    counts, _ = features(bars[:at + 1], side, None)
    return 0 < counts["w32_count"] < 90 and counts["w64_count"] == counts["w96_count"] == at


def new_area(bars, side, at, end, parent):
    """Return an upper bound after two confirmed departures from the old area."""
    if parent is None or not 0 <= parent[0] <= end - 89 < end < at < len(bars):
        return None
    old = bars[parent[0]:end - 89]
    if len(old) < 32:
        return None
    sign = 1 if side == "long" else -1
    close = [round(sign * bar["Close"], 9) for bar in bars[:at + 1]]
    midpoint = [round(sign * (bar["Open"] + bar["Close"]) / 2, 9) for bar in bars[:at + 1]]
    far = "High" if sign == 1 else "Low"
    unit = round(median(bar["High"] - bar["Low"] for bar in bars[end - 89:end + 1]), 9)
    paid_edge = max(close[parent[0]:end - 89])
    old_center = median(midpoint[parent[0]:end - 89])
    old_wick = max(round(sign * bar[far], 9) for bar in old)
    if unit <= 0 or median(close[end - 7:end + 1]) <= old_wick:
        return None
    # A brief penetration of the old rail can still belong to a broad box.
    # Require the intervening return to fail before the old trading centre,
    # and the next departure to be confirmed by separate closed bars.
    starts = [i for i in range(end - 88, end)
              if close[i - 1] <= paid_edge < min(close[i:i + 2])]
    if len(starts) < 2:
        return None
    confirmation = starts[-1]
    for retest in reversed(starts[:-1]):
        returned = min(close[retest + 2:confirmation])
        if (returned <= paid_edge and max(close[retest:retest + 2]) - returned >= unit - 1e-9
                and min(midpoint[retest + 2:end + 1]) > old_center):
            break
    else:
        return None
    local_edge = max(round(sign * bar[far], 9) for bar in bars[retest:end + 1])
    if close[at] <= local_edge:
        return None
    return dict(start=retest, end=end, confirmation=confirmation + 1,
                old_paid_edge=sign * paid_edge, old_center=sign * old_center,
                old_wick=sign * old_wick, unit=unit)
