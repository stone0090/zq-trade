"""Test whether the actionable outer edge is new or already has an older reaction history."""
import numpy as np

from forward_displacement import evidence
from 旧层脱离到当前新价位的最大根数 import visits


def short_balance(bars, at, side):
    displacement = evidence(bars, at, side)
    if len(displacement) < 2:
        return {}
    sign = 1 if side == 'long' else -1
    h, l, c = np.asarray([[sign * row[key] for row in bars[:at+1]]
                          for key in ('High' if sign == 1 else 'Low',
                                      'Low' if sign == 1 else 'High', 'Close')])
    unit = float(np.median(h[at-32:at] - l[at-32:at]))
    if unit <= 0 or c[at] <= c[at-1]:
        return {}
    start = max(0, at - 180)
    earlier_extremes = np.unique(h[start:at])
    quotes = earlier_extremes[(c[at-1] <= earlier_extremes) & (earlier_extremes < c[at])]
    # A close through a historically tested quote can follow a local migration
    # while still acting on the old edge. Count completed, separate reactions.
    for quote in quotes:
        reactions = visits(h, l, c, start, at-1, float(quote), unit, .5)
        if len(reactions) >= 2 and at - reactions[0][1] + 1 >= 90:
            return {}
    return {'displacement': displacement}
