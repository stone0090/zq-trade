"""Track each candidate band through actual closes and completed reactions."""
from dataclasses import dataclass
from statistics import median

import numpy as np

from boundary_ranges import observations
from level_bands_history import crossed_bands


@dataclass(frozen=True)
class Track:
    interval: tuple[float, float]
    tests: tuple[int, ...]
    orientation: int
    closes: tuple[int, ...]
    reversed_at: int | None


def catalog(bars, at, side):
    """Combine bands supported by completed price tests before the crossing."""
    data = {}
    for band in crossed_bands(bars, at, side, 180):
        price_range = (band.quotes[0],band.quotes[-1])
        tests, roles = data.setdefault(price_range, (set(),set()))
        tests.update(band.touches)
        roles.add(band.approach)
    for observed in observations(bars[:at+1], at, side):
        price_range = tuple(sorted((observed.inner,observed.outer)))
        tests, roles = data.setdefault(price_range, (set(),set()))
        tests.update((observed.first_test,observed.second_test))
        roles.add('from_inside')
    return [(key,tuple(sorted(tests)),len(roles)) for key,(tests,roles) in data.items()]


def features(bars, at, side):
    sign = 1 if side == 'long' else -1
    tr = np.asarray([b['High']-b['Low'] for b in bars[max(0,at-32):at]])
    scale = float(np.median(tr)) if len(tr) else 0.0
    if scale <= 0:
        return [], []
    o,h,l,c = np.asarray([[b[name] for b in bars] for name in ('Open','High','Low','Close')])
    tracks, facts = [], []
    for interval, tests, roles in catalog(bars,at,side):
        lower, upper = sorted(sign*q for q in interval)
        mark = sign*c[at:]
        regime = np.where(mark>upper,1,np.where(mark<lower,-1,0))
        reverse = np.flatnonzero(regime == -1)
        if regime[0] != 1:
            continue
        stop = int(reverse[0]) if len(reverse) else len(regime)
        if not stop:
            continue
        active = regime[:stop]
        flips = int(np.count_nonzero(regime[1:] != regime[:-1]))
        first, last = tests[0], tests[-1]
        old = sign*c[first:at]
        body_clear = sign*o[at] <= upper < sign*c[at]
        wick_clear = sign*(l[at] if sign==1 else h[at]) > upper
        margin = (mark[0]-upper)/scale
        peak = (max(mark[:stop])-upper)/scale
        direct = abs(sign*c[at-1]-upper)/scale
        visited_inside = np.mean(old > upper)
        tracks.append(Track(interval,tests,sign,tuple(map(int,regime)),at+stop if stop<len(regime) else None))
        facts.append((len(tests),roles,at-last,last-first,(upper-lower)/scale,
                      margin,direct,body_clear,wick_clear,visited_inside,
                      stop/len(regime),np.mean(active==1),flips/len(regime),peak,
                      (mark[-1]-upper)/scale))
    return tracks, np.asarray(facts,dtype=float)
