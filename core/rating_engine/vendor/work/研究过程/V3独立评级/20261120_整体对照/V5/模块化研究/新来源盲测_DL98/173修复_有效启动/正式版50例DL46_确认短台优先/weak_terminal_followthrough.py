"""A weak final continuation inherits the first confirmed crossing one bar earlier."""
from statistics import median

from outer_close_clock import crosses


def choose(bars, incumbent, pool, grade):
    at,side = incumbent
    a = at-1
    if at != len(bars)-1 or grade != 'C' or (a,side) not in pool:
        return incumbent, {}
    sign = 1 if side=='long' else -1
    c = [sign*b['Close'] for b in bars]
    unit = median(b['High']-b['Low'] for b in bars[at-32:at])
    if unit <= 0 or not 0 < c[at] - c[a] <= unit/2 or c[a]-c[a-1] < unit/2:
        return incumbent, {}
    for proof in crosses(bars,at,side,{a}):
        quote=sign*proof['quote']
        if proof['outside_at_incumbent_open'] and c[at]>quote:
            return (a,side),proof
    return incumbent, {}
