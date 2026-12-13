"""Recover a verified PT consensus when the native observation has fewer than 90 bars."""
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
STATE = TARGET / '历史平台与未试价/研究库候选入口.py'
WINDOW = TARGET / '窗口主动回溯/在场试价.py'
state, market = (runpy.run_path(str(p)) for p in (STATE, WINDOW))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))
phase = market['early']
ENGINE = TARGET / '价带双边界/实际评档-早窗证据.py'


def observed(data, p, reading, model):
    a, z = reading['prelaunch']
    at, side, _ = guard['point'](p)
    launch = reading['launch']
    assert a < z < launch <= at
    if z - a + 1 >= 90 or reading['features']['completed']:
        return None
    sign = 1 if side == 'long' else -1
    bars = phase['normalize'](data['bars'][:at + 1], side)
    opts, _, _ = market['choices'](data, p, reading, model)
    support = {}
    for q in opts:
        left, end = q['span']
        lo, hi = sorted(sign * x for x in q['band'])
        if (not q['closed'] or not q['is_same'] or end - left + 1 < 90 or lo != hi
            or bars[at]['Close'] <= hi or not any(
                c['Open'] <= lo < c['Close'] for c in bars[launch:at + 1]
            )):
            continue
        events = q['events']
        if not all(visit['departure'] == 'volatility' for visit in events):
            continue
        family = (lo, tuple(left + x['peak'] for x in events))
        support.setdefault(family, {})[left] = q

    if len(support) != 1:
        return None
    (quote, marked), starts = next(iter(support.items()))
    if len(starts) < 2:
        return None
    left = max(starts)
    selected = starts[left]
    unit = selected['phase']['unit']
    assert unit > 0
    tests = selected['events']
    weakest = min((bars[left + e['peak']]['High'] - bars[left + e['away']]['Close']) / unit for e in tests)
    certificate = dict(pivots=list(marked), band=[quote, quote], parent=selected['span'], launch=launch,
                       supporting_starts=sorted(starts), algorithm='same_PT_on_independently_supported_real_windows')
    return dict(offer=dict(band=selected['band'], events=tests, span=selected['span'], weakest_retreat=weakest),
                proof=certificate)


def run():
    cohorts = scope.read(phase['PAIR_LOCK'])
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                code={str(p): scope.sha(p) for p in (Path(__file__), STATE, WINDOW, ENGINE, BASE, phase['PAIR_LOCK'])})
    scope.save_once(HERE / '不足90窗事实封存.json', lock)
    for role in ('development', 'validation'):
        data, count = {}, Counter()
        for row, p, reading in state['rows'](role):
            if p['grades']['dl'] != 'S' or p['grades']['pt'] != 'B' or not reading:
                continue
            market = row['dataset']
            tag = '|'.join((market['market'], market['symbol'].upper(), row['cluster']))
            candidate = observed(market, p, reading, cohorts['groups'][tag] if role == 'development' else cohorts['full'])
            if candidate is None:
                continue
            info = next((q for q in row['reference']['cells'] if q['dim'] == 'pt'
                         and guard['point'](p) == (q['at'], q['side'], q['input_sha'])), None)
            expected = info['reference'] if info and guard['record'](row['reference'], p)['prefix']['dl'] else None
            count[str(expected)] += 1
            data[row['id']] = dict(symbol=market['symbol'], candidate=candidate, reference=expected,
                                   market=scope.scope.digest(market))
            print(role, market['symbol'], expected, candidate, flush=True)
        scope.save_once(HERE / (role + '不足90同价事实.json'), dict(seal=lock, role=role, cases=data, counts=dict(count)))
        print(role, dict(count), flush=True)


if __name__ == '__main__':
    run()

