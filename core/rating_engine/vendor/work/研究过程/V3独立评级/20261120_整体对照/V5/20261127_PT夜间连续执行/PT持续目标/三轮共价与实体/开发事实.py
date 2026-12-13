"""Isolate loss of a common narrow retest price specifically at the real first launch."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
CURRENT = TARGET / '实证价带分档消融/研究库候选入口.py'
SCAN = TARGET / '三轮水平线可达/开发扫描.py'
FALLBACK = TARGET / '缺观察窗补证/空头门禁.py'
state, geometry, windows = (runpy.run_path(str(path)) for path in (CURRENT, SCAN, FALLBACK))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))
normalize, measure, current, point_cells, common_count = (
    geometry[k] for k in ('normalize', 'measure', 'current', 'point_cells', 'common_count'))


def resolve(data, p, view, quote, launch):
    start, end = view
    at, side, _ = guard['point'](p)
    assert start <= end < launch <= at
    bars = normalize(data['bars'][:at + 1], side)
    rows = bars[start:end + 1]
    unit = median(q['High'] - q['Low'] for q in rows[-64:])
    if unit <= 0:
        return None
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * q for q in quote)
    events = current(measure(rows, (lo, hi), unit))
    if len(events) < 3:
        return None
    bodies = [(i, q['Open'], min(q['Close'], bars[at]['Close']))
              for i, q in enumerate(bars[launch:], launch)
              if q['Open'] < min(q['Close'], bars[at]['Close'])]
    if not any(o <= lo < c and o <= hi < c for _, o, c in bodies) and not (
        any(o <= (lo + hi) / 2 < c for _, o, c in bodies)):
        return None
    members = {k: i for i, e in enumerate(events) for k in e['contacts']}
    endpoints, _ = point_cells(rows, lo, hi, unit)
    endpoints = sorted(set(endpoints) | {q for _, o, c in bodies for q in (o, c) if lo < q < hi})
    supports = []
    for i, level in enumerate(endpoints):
        middle = level + (endpoints[i + 1] - level) / 2 if i + 1 < len(endpoints) else None
        for candidate in (level, middle):
            if candidate is None:
                continue
            group = current(measure(rows, (candidate, candidate), unit))
            if common_count(group, members) >= 3:
                touched = [k for k, o, c in bodies if o <= candidate < c]
                supports.append((candidate * sign, touched))
    traded = [q for q, k in supports if k]
    if not supports:
        return dict(window=view, band=quote, launch=launch, bodies=bodies, amount=0,
                    supported=None, traded=None, events=[e['peak'] + start for e in events])
    natural = [q for q, _ in supports]
    return dict(window=view, band=quote, launch=launch, bodies=bodies, amount=len(supports),
                supported=[min(natural), max(natural)], traded=[min(traded), max(traded)] if traded else None,
                events=[e['peak'] + start for e in events])


def fallback(data, p):
    offer = windows['choose'](windows['study']['compute'](data, p))
    if offer is None:
        return None
    start, end = offer['window']
    return resolve(data, p, [start, end], offer['band'], end + 1)


def run():
    by_mode = Counter()
    facts = {}
    for row, p, reading in state['rows']('development'):
        if p['grades']['pt'] != 'A' or p['grades']['dl'] != 'S':
            continue
        m, i = row['dataset'], row['id']
        cell = next((c for c in row['reference']['cells'] if c['dim'] == 'pt' and guard['point'](p) ==
                     (c['at'], c['side'], c['input_sha'])), None)
        label = cell['reference'] if cell and guard['record'](row['reference'], p)['prefix']['dl'] else None
        mode = 'established' if reading else 'fallback'
        result = (resolve(m, p, reading['prelaunch'], reading['band'], reading['launch'])
                  if reading else fallback(m, p))
        disposition = ('no_band_evidence' if result is None else 'no_common_price' if result['supported'] is None
                       else 'no_body_cross_at_common_price' if result['traded'] is None
                       else 'body_cross_at_common_price')
        by_mode[mode + '/' + disposition + '/' + str(label)] += 1
        if label == 'B' or disposition == 'no_body_cross_at_common_price':
            print(m['symbol'], label, mode, disposition, result, flush=True)
        facts[i] = dict(symbol=m['symbol'], reference=label, disposition=disposition,
                        mode=mode, result=result, market=scope.scope.digest(m))
    scope.save_once(HERE / '开发分档实体共价.json',
                    dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
                         script=scope.sha(Path(__file__)), counts=dict(by_mode), facts=facts))
    print(dict(by_mode), flush=True)


if __name__ == '__main__':
    run()

