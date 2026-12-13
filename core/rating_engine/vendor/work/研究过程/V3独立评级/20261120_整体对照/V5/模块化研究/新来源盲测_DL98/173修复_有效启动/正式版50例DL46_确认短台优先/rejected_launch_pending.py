"""Recognize the current opposite pressure after a launch is rejected."""
from statistics import median


def choose(bars, incumbent, pool, grade):
    at,side = incumbent
    last = len(bars)-1
    alternate = 'short' if side=='long' else 'long'
    if last-at<6 or last-at>24 or (last,alternate) not in pool:
        return incumbent, {}
    sign = 1 if side=='long' else -1
    high, low = ('High','Low') if sign==1 else ('Low','High')
    h, l, o, c = ([sign*b[k] for b in bars] for k in (high,low,'Open','Close'))
    unit = median(x-y for x,y in zip(h[at-32:at],l[at-32:at]))
    if unit <= 0 or c[at]<=o[at] or max(c[last-2:])>=c[at]:
        return incumbent, {}
    if grade=='S' and c[last] >= o[at]:
        return incumbent, {}
    if max(h[at+1:last-2],default=c[at])<c[at]+unit:
        return incumbent, {}
    floor, ceiling = min(l[at+1:]), max(h[at+1:])
    if (c[last]-floor)*4 > ceiling-floor:
        return incumbent, {}
    # Require a real return from the upper part, followed by acceptance
    # around the other edge as the original breakout stays rejected.
    peak = at+1+max(range(last-at),key=lambda i:h[at+1+i])
    for failure in range(peak,min(last,peak+3)):
        if h[failure]-max(o[failure],c[failure]) < unit or c[failure]>c[at]:
            continue
        if min(l[failure:])>floor or len(c[failure+1:])<3:
            continue
        if max(c[failure+1:])>=c[at] or max(c[failure+1:])-floor>2*unit:
            continue
        return (last,alternate),{'rejection':failure,'floor':floor*sign,'ceiling':ceiling*sign}
    return incumbent, {}
