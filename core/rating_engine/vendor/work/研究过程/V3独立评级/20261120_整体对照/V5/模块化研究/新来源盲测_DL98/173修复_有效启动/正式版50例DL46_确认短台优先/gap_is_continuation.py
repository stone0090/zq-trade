"""Find the existing clock when a separated gap only extends an accepted move."""
from statistics import median

from outer_close_clock import crosses
from terminal_launch import launch_at


def choose(bars, incumbent, pool, grade):
    if grade != 'C':
        return incumbent, {}
    t,side = incumbent
    sign = 1 if side=='long' else -1
    high = [sign*b['High' if sign==1 else 'Low'] for b in bars]
    low = [sign*b['Low' if sign==1 else 'High'] for b in bars]
    close = [sign*b['Close'] for b in bars]
    unit = median(x-y for x,y in zip(high[t-32:t],low[t-32:t]))
    if unit <= 0 or low[t] <= high[t-1]:
        return incumbent, {}
    nearby = {i for i,s in pool if s==side and t-8<=i<t-1}
    valid = {}
    for proof in crosses(bars, t, side, nearby):
        at,quote = proof['at'], sign*proof['quote']
        if not proof['sustained'] or close[t-1] < quote or min(low[t:]) <= quote:
            continue
        if min(low[at+1:t]) > quote + unit/4:
            continue
        if any(max(x,y)<quote for x,y in zip(close[at+1:t-1],close[at+2:t])):
            continue
        if close[at] <= sign*bars[at]['Open']:
            continue
        # Either a conventional departure or a test whose next bar
        # closes farther out while still trading around the same boundary.
        next_retest = low[at+1]<=quote+unit/4 and close[at+1]>close[at]
        if not next_retest and launch_at(bars[:t],at,side) is None:
            continue
        valid[at] = proof
    if len(valid)!=1:
        return incumbent, {}
    at,proof = next(iter(valid.items()))
    return (at,side),proof
