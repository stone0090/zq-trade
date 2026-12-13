"""Count independent tests at a higher PT price that the final entry gap skipped."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
STATE = TARGET / '短窗同段共价/研究库候选入口.py'
BRIDGE = TARGET / '早段端点归属/早窗取证.py'
CELLS = TARGET / '三轮水平线可达/开发扫描.py'
state, phase, cells = (runpy.run_path(str(p)) for p in (STATE, BRIDGE, CELLS))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))
normalize, measure = (phase[k] for k in ('normalize', 'measure'))


def independent(history, quote, unit):
    result = measure(history, (quote, quote), unit)
    eps = max(unit * 1e-8, 1e-12)
    groups = []
    pending = result['pending']
    # Ongoing contacts are a conservative potential third observation.
    for event in [*phase['NOW'](result), *([dict(pending, pending=True)] if pending else [])]:
        if groups:
            previous = groups[-1]
            between = range(previous['contacts'][-1] + 1, event['contacts'][0])
            full_away = [k for k in between if history[k]['High'] < quote - eps]
            separate = any(b == a + 1 for a, b in zip(full_away, full_away[1:]))
            if not separate:
                extended = {**previous, 'contacts': previous['contacts'] + event['contacts']}
                if event.get('pending'):
                    extended['contains_pending'] = True
                groups[-1] = extended
                continue
        groups.append(event)
    return groups


def proposal(data, p, reading, model):
    at, side, digest = guard['point'](p)
    first, last = reading['prelaunch']
    launch = reading['launch']
    assert first < last < launch <= at
    ctx = phase['Context'].freeze(data, at, side)
    assert phase['digest'](ctx.dataset) == digest
    raw = ctx.dataset['bars']
    folded = normalize(raw, side)
    sign = 1 if side == 'long' else -1
    outer_band = sorted(sign * p for p in reading['band'])
    recent = folded[launch:at]
    # The quote must sit between traded ranges. A body gap with a wick
    # that actually touched the level is recorded under a different route.
    gap = (max((c['High'] for c in folded[max(launch - 1, 0):at])),
           min(folded[at][k] for k in ('Open', 'Low', 'Close')))
    unit = median(x['High'] - x['Low'] for x in folded[max(0, first, last - 63):last + 1])
    if unit <= 0 or gap[0] >= gap[1]:
        return None

    lo, hi = max(gap[0], sum(outer_band) / 2), gap[1]
    if lo >= hi:
        return None
    incoming = (launch == at and first > 0 and folded[first - 1]['Low'] > hi
                and folded[first]['Open'] < hi and first in reading['counted_peaks'])
    through_lower = (len(recent) >= 2 and all(b['Open'] < b['Close'] for b in recent)
                    and outer_band[1] < lo and recent[0]['Open'] <= outer_band[0]
                    and recent[-1]['Close'] > outer_band[1])
    if not (incoming or through_lower):
        return None

    starts = {first}
    for left, end in phase['candidate_windows'](ctx, [first, last]):
        if end != last:
            continue
        details = phase['facts'](raw, left, first, last)
        if phase['closed_before_boundary'](details) and phase['compare'](model, {'evidence': details}) is True:
            starts.add(left)

    intervals = {}
    counts = Counter()
    for left in sorted(starts):
        # Include the preceding actual bar to resolve the incoming side.
        # Its confirmations cannot be attributed to the proposed window.
        prior = max(0, left - 1)
        history = folded[prior:last + 1]
        observed = {b['High'] for b in history[1:] if lo < b['High'] < hi}
        boundary, interior = cells['point_cells'](history, lo, hi, unit)
        quotes = observed | {q for q in boundary if lo < q < hi} | {v[2] for v in interior}
        for quote in quotes:
            events = [e for e in independent(history, quote, unit) if prior + e['first'] >= left]
            qualified = [e for e in events if not e.get('pending')]
            total = len(events)
            counts[total] += 1
            if total == 2 and len(qualified) == 2 and quote in observed:
                indexes = tuple(prior + e['peak'] for e in qualified)
                intervals.setdefault((quote, indexes), []).append(left)

    flags = dict(inherited_first_from_counter_side_gap=incoming,
                 lower_band_only_traversed_before_outer_gap=through_lower)
    selected = [dict(price=sign * k[0], peaks=k[1], supports=sorted(v)) for k, v in
                sorted(intervals.items(), key=lambda x: (-x[0][0], x[0][1]))]
    best = selected[0] if selected else None
    use = bool(best and len(best['supports']) >= 2 and max(counts, default=0) == 2)
    return dict(branches={key: bool(value and use) for key, value in flags.items()},
                window=[first, last], gap=sorted(sign * q for q in gap), native_band=reading['band'],
                gap_region=sorted(sign * q for q in (lo, hi)), checked_starts=sorted(starts),
                possible_independent_counts=dict(counts), best=best, candidate_levels=selected[:8],
                at=at, launch=launch)


def run(role):
    assert role in ('development', 'validation')
    family = scope.read(phase['PAIR_LOCK'])
    seal = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                paths={str(p): scope.sha(p) for p in (Path(__file__), STATE, BASE, BRIDGE, CELLS, phase['PAIR_LOCK'])})
    lock = HERE / '缺口两轮封存.json'
    if role == 'development':
        scope.save_once(lock, seal)
    else:
        assert scope.read(lock) == seal
    cases, counts = {}, Counter()
    for row, p, reading in state['rows'](role):
        if not reading or p['grades']['dl'] != 'S' or p['grades']['pt'] not in ('A', 'B'):
            continue
        i, market = row['id'], row['dataset']
        key = '|'.join((market['market'], market['symbol'].upper(), row['cluster']))
        model = family['groups'][key] if role == 'development' else family['full']
        result = proposal(market, p, reading, model)
        if result is None:
            continue
        pt = next((r for r in row['reference']['cells'] if r['dim'] == 'pt'
                 and (r['at'], r['side'], r['input_sha']) == guard['point'](p)), None)
        label = pt['reference'] if pt and guard['record'](row['reference'], p)['prefix']['dl'] else None
        cases[i] = dict(symbol=market['symbol'], market=scope.scope.digest(market), ref=label, proof=result)
        counts['eligible/' + str(label)] += 1
        for key, value in result['branches'].items():
            counts[key + '/' + str(label)] += value
        print(role, market['symbol'], label, result, flush=True)
    scope.save_once(HERE / (role + '缺口两轮证据.json'), dict(seal=seal, role=role, cases=cases, counts=dict(counts)))
    print(role, dict(counts), flush=True)


if __name__ == '__main__':
    import sys
    run(sys.argv[1])

