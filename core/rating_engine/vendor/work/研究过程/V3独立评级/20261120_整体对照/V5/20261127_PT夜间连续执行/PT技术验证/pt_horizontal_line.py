"""Independently propose and check one horizontal PT object from one DL window.

The research module consumes frozen bars and one explicit DL context. It runs no
other dimensions and does not assign S/A/B/C. Two nomination methods feed the
same event detector, eligibility conditions, and line selection.
"""
from statistics import median

import numpy as np
from scipy.signal import find_peaks

from scripts.v3_benchmark.modular_v5.contracts import ModuleResult
from scripts.v3_benchmark.modular_v5.pt import normalize
from scripts.v3_benchmark.modular_v5.pt_episodes import tests
from scripts.v3_benchmark.modular_v5.pt_pool import confirmed_groups, auto_band


def geometry(rows, unit):
    """Propose a shared level from the intersection of real swing tolerances."""
    high = np.asarray([b['High'] for b in rows])
    close = np.asarray([b['Close'] for b in rows])
    peaks = list(map(int, find_peaks(high, prominence=unit)[0]))
    if high[0] >= high[1] and high[0]-float(np.min(close[1:])) >= 2*unit:
        peaks.insert(0, 0)
    # A single tolerance per settlement series, shared across price levels
    # and directions. Different episodes must subsequently corroborate it.
    tops = sorted(set(float(high[i]) for i in peaks))
    half = unit*.5
    for i, lower in enumerate(tops):
        upper_index = int(np.searchsorted(tops, lower+unit, side='right'))-1
        if upper_index <= i:
            continue
        upper = tops[upper_index]
        low_center, high_center = upper-half, lower+half
        yield (low_center+high_center)/2
        yield float(np.clip(median(tops[i:upper_index+1]),low_center,high_center))


def evidence(rows, band, unit):
    """Keep touches, completed returns, and current occupancy distinct."""
    lo,hi = band
    eps = max(unit*1e-8,1e-12)
    o,h,l,c = np.asarray([[b[k] for k in ('Open','High','Low','Close')] for b in rows]).T
    chronological = tests(rows,band,unit)
    completed = [r for r in chronological if r['accepted']]
    contacts = np.flatnonzero((h>=lo-eps)&(l<=hi+eps)).tolist()
    up = np.flatnonzero((o < lo-eps)&(c > hi+eps)).tolist()
    down = np.flatnonzero((o > hi+eps)&(c < lo-eps)).tolist()
    gaps = (np.flatnonzero((c[:-1] < lo-eps)&(o[1:] > hi+eps))+1).tolist()
    outside = (o>hi+eps)&(c>hi+eps)
    first_outside_last = len(rows)
    for active in outside[::-1]:
        if not active:
            break
        first_outside_last -= 1
    last_probe = contacts[-1] if contacts else None
    last_departure = completed[-1]['away'] if completed else None
    stale = bool(len(rows)-first_outside_last >= 3)
    return dict(completed=completed,contacts=contacts,body_beyond=up,body_recovery=down,
                gap_beyond=gaps,fully_outside_from=first_outside_last if stale else None,
                upper_occupancy=float(np.mean((o+c)/2 > hi+eps)),
                probe_pending=last_probe is not None and (last_departure is None or last_probe>last_departure),
                last_probe=last_probe,chronological=chronological)


def grade_free_choice(rows, observed_close, centers, unit):
    """Apply identical chronology and ordering to both price proposal methods."""
    highs = np.asarray([b['High'] for b in rows])
    frontier = float(np.quantile(highs,.85))
    candidates = []
    for center in sorted(centers):
        band = (center-unit*.5,center+unit*.5)
        facts = evidence(rows,band,unit)
        probes = facts['completed']
        side_of_box = center >= frontier-unit and facts['upper_occupancy'] <= .30
        current = facts['fully_outside_from'] is None
        candidate = dict(center=center,band=band,facts=facts,count=len(probes),
                         box_edge=bool(side_of_box),current=current,
                         eligible=bool(side_of_box and current and len(probes)>=3))
        candidates.append(candidate)
    # Favor repeatable edge evidence. Subsequent ties are geometric and
    # independent from annotation and sample membership.
    def rank(item):
        f = item['facts']
        return (item['eligible'],item['box_edge'],item['current'],min(item['count'],4),
                -abs(item['center']-frontier)/unit,
                f['last_probe'] if f['last_probe'] is not None else -1,
                -abs(item['center']-observed_close)/unit)
    return sorted(candidates,key=rank,reverse=True)


def expose(row, begin, side):
    price = lambda x:x if side=='long' else -x
    fact = row['facts']
    def events(rows):
        return [dict(**{**r,'peak':r['peak']+begin,'away':r['away']+begin,
                         'contacts':[i+begin for i in r['contacts']]}) for r in rows]
    def absolute(key):
        return fact[key]+begin if fact[key] is not None else None
    return dict(center=price(row['center']),band=sorted(map(price,row['band'])),
                eligible=row['eligible'],completed_count=row['count'],current=row['current'],
                box_edge=row['box_edge'],last_probe=absolute('last_probe'),pending=fact['probe_pending'],
                accepted=events(fact['completed']),events=events(fact['chronological']),
                contacts=[i+begin for i in fact['contacts']],
                body_cross=[i+begin for i in fact['body_beyond']],
                recovery=[i+begin for i in fact['body_recovery']],
                gap_cross=[i+begin for i in fact['gap_beyond']],
                beyond_since=absolute('fully_outside_from'), occupancy=fact['upper_occupancy'])


def analyze(context):
    dims = {'parent':context.parent}
    if context.parent is None:
        return ModuleResult('pt',context.key,'pt_horizontal_line_v1','missing_evidence',
                            {'reason':'missing_parent'},dims).validate(context)
    a,b = context.parent
    if b-a+1 < 90:
        return ModuleResult('pt',context.key,'pt_horizontal_line_v1','blocked',
                            {'reason':'parent_under_90'},dims).validate(context)
    rows = normalize(context.dataset['bars'][a:b+1],context.side)
    unit = max(float(median(r['High']-r['Low'] for r in rows[-64:])),1e-10)
    current_close = context.dataset['bars'][-1]['Close'] * (1 if context.side=='long' else -1)
    legacy = {float(np.mean(auto_band(rows)))}
    legacy.update(float(r['level']) for r in confirmed_groups(rows))
    shared = set(geometry(rows,unit)) - legacy
    options = grade_free_choice(rows,current_close,legacy|shared,unit)
    candidates = [('legacy_nomination',[r for r in options if r['center'] in legacy]),
                  ('shared_nomination',options)]
    results = {}
    for name, pool in candidates:
        items = [dict(expose(r,a,context.side),origin='legacy' if r['center'] in legacy else 'shared')
                 for r in pool]
        top = items[0]
        results[name] = dict(candidate=top, selected=top if top['eligible'] else None, pool=items)
    return ModuleResult('pt',context.key,'pt_horizontal_line_v1','measured',
                        dict(unit=unit,**results),dims).validate(context)

