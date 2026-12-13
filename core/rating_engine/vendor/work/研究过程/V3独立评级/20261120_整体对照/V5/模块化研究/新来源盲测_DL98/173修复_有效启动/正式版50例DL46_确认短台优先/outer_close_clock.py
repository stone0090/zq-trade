"""Locate the first accepted close through the repeatedly tested outer price."""
from dataclasses import asdict, dataclass
from statistics import median

import numpy as np

from swing_reclaim import local_turns


@dataclass(frozen=True)
class EdgeCross:
    at: int
    quote: float
    first_test: int
    last_test: int
    sustained: bool
    outside_at_incumbent_open: bool


def crosses(bars, incumbent, side, time_filter=None):
    sign = 1 if side == 'long' else -1
    h, l, o, c = np.asarray([[sign * bar[k] for bar in bars] for k in (
        'High' if sign == 1 else 'Low', 'Low' if sign == 1 else 'High', 'Open', 'Close')])
    unit = float(median((h-l)[max(0, incumbent-32):incumbent]))
    if unit <= 0:
        return []
    evidence = {}
    for at in range(max(96, incumbent-24), min(len(c), incumbent+13)):
        if time_filter is not None and at not in time_filter:
            continue
        if c[at] <= c[at-1] or c[at] <= o[at]:
            continue
        start = max(0, at-180)
        peaks, _ = local_turns(h, l, start, at)
        # A repeated edge requires independent visits separated by real
        # movement to the inside. Adjacent shadows are a single test.
        for right, last in enumerate(peaks):
            for first in reversed(peaks[:right]):
                if abs(h[last]-h[first])>unit/2 or h[last]-min(l[first+1:last+1])<unit:
                    continue
                quote = max(h[first],h[last])
                if not c[at-1] <= quote < c[at]:
                    continue
                if max(c[last+1:at], default=quote)>quote:
                    continue
                prior_to_eval = c[at+1:]
                sustained = not np.any((prior_to_eval[:-1]<quote-unit)&(prior_to_eval[1:]<quote-unit))
                edge = EdgeCross(at, float(sign*quote), first, last, sustained, bool(o[incumbent]>quote))
                key = (at, quote)
                previous = evidence.get(key)
                if previous is None or edge.first_test<previous.first_test:
                    evidence[key] = edge
    return [asdict(e) for e in evidence.values()]


def earlier_continuation(bars, incumbent, pool):
    """Prefer a proven earlier crossing while today's move still owns the same quote."""
    at, side = incumbent
    sign = 1 if side == 'long' else -1
    close = [sign*b['Close'] for b in bars]
    sign_low = [sign*b['Low' if sign==1 else 'High'] for b in bars]
    unit = median(b['High']-b['Low'] for b in bars[at-32:at])
    if unit <= 0:
        return incumbent, {}
    output = {}
    for e in crosses(bars,at,side,{i for i,s in pool if s==side and i<at}):
        a, quote = e['at'], sign*e['quote']
        if not e['outside_at_incumbent_open'] or not e['sustained'] or close[-1] <= quote:
            continue
        if close[a]-close[a-1] < unit or min(sign_low[a+1:])>quote+unit/4:
            continue
        if any(max(x,y)<quote for x,y in zip(close[a+1:],close[a+2:])):
            continue
        output[a] = e
    if len(output)!=1:
        return incumbent, {}
    a,e = next(iter(output.items()))
    return (a,side),e


def later_outer_boundary(bars, incumbent, pool):
    """Keep the same advance, then check where it first crossed the pre-existing outer edge."""
    at, side = incumbent
    sign = 1 if side == 'long' else -1
    close = [sign*b['Close'] for b in bars]
    high = sign*bars[at]['High' if sign==1 else 'Low']
    op = sign*bars[at]['Open']
    if close[at] <= op or not at<len(bars)-1:
        return incumbent, {}
    output = {}
    times = {i for i,s in pool if s==side and at<i<=at+6}
    for e in crosses(bars,at,side,times):
        a, quote = e['at'], sign*e['quote']
        if e['last_test']>=at or quote<=high or not e['sustained']:
            continue
        if sign*bars[a]['Open']>=quote or min(close[at+1:a],default=op)<op:
            continue
        if close[-1]<=quote:
            continue
        output[a] = e
    if len(output)!=1:
        return incumbent, {}
    a,e = next(iter(output.items()))
    return (a,side),e


def confirmed_outer(bars, incumbent, pool):
    """Keep a confirmed release unless the later exterior has its own launch."""
    from swing_break_retest import break_at
    from terminal_launch import launch_at

    point,proof = later_outer_boundary(bars,incumbent,pool)
    at,side = incumbent
    later,_ = point
    if later <= at+1:
        return incumbent, {}
    prior_break = break_at(bars[:at+3],at,side)
    if prior_break is not None and not (break_at(bars[:later+3],later,side) or
                                        launch_at(bars[:later+3],later,side)):
        return incumbent, {}
    return point,proof


def live_retested_launch(bars, incumbent, pool, grade):
    """Prefer an earlier release only after an advance and a real retest."""
    at,side = incumbent
    if grade != 'C' or at != len(bars)-1:
        return incumbent, {}
    sign = 1 if side=='long' else -1
    unit = median(b['High']-b['Low'] for b in bars[at-32:at])
    if unit <= 0 or sign*(bars[at]['Close']-bars[at-1]['Close']) >= unit:
        return incumbent, {}
    point,proof = earlier_continuation(bars,incumbent,pool)
    earlier,_ = point
    if earlier==at:
        return incumbent, {}
    quote = sign*proof['quote']
    close = [sign*b['Close'] for b in bars[earlier:]]
    low = [sign*b['Low' if sign==1 else 'High'] for b in bars[earlier:]]
    advanced = [i for i,(a,b) in enumerate(zip(close,close[1:]),1) if min(a,b)>=quote+unit]
    if not advanced or min(low[advanced[0]+1:],default=quote+unit)>quote+unit/4:
        return incumbent, {}
    return point,proof
