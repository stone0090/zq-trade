"""Test sustained S-grade PT proof while keeping the original consolidation."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
SOURCE = TARGET / '两轮价带与启动/研究库候选入口.py'
SAME = TARGET / 'S档强反应/退回整理核心/开发核验.py'
state, core = (runpy.run_path(str(p)) for p in (SOURCE, SAME))
scope, guard, BASE = (state[i] for i in ('scope', 'guard', 'BASE'))
normalize, measure = (core[key] for key in ('normalize', 'measure'))


def observed(data, p, reading, triples=None):
    a, z = reading['prelaunch']
    first = reading['launch']
    at, side, _ = guard['point'](p)
    assert a <= z < first <= at
    bars = data['bars'][:at + 1]
    signed = normalize(bars, side)
    pre = signed[a:z + 1]
    unit = median(q['High'] - q['Low'] for q in pre[-64:])
    if unit <= 0:
        return None
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * k for k in reading['band'])
    native = measure(pre, (lo, hi), unit)
    kept = [r for r in native['standard'] if r['era'] == native['final_era']]
    if len(kept) < 3:
        return None
    if triples is None:
        triples = core['study'](data, p, reading)
    if not triples:
        return None
    born = [a + e['peak'] for e in kept]
    day = [q['time'][:10] for q in bars]
    trading_days = {k: i for i, k in enumerate(dict.fromkeys(day))}
    latest = born[-3:]
    pure_volatility = all(q['departure'] == 'volatility' for q in kept[-3:])
    armed = signed[first]['Open'] > hi and signed[first - 1]['Close'] < lo and signed[at]['Close'] > hi
    kinds = {}
    counts = Counter()

    for spec in triples:
        tests = spec['points']
        sessions = [trading_days[day[j]] for j in tests]
        openings = all(j > 0 and day[j - 1] != day[j] for j in tests)
        consecutive = all(b == a + 1 for a, b in zip(sessions, sessions[1:]))
        no_other_regime = not native['releases']
        held = spec['terminal_holds']
        triple_new = tests == latest

        if openings and consecutive and tests == born[:3] and no_other_regime and all(spec['close_beyond_core']):
            counts['opening_only'] += 1
            if armed and held:
                kinds['opening_retests_then_open_clear'] = spec

        if (triple_new and pure_volatility and native['releases']
                and all(spec['full_bodies_beyond_core'])):
            counts['renewed_core_only'] += 1
            highest = max(sign * q for q in spec['peak_prices'])
            if held and signed[at]['Close'] > highest and any(
                b['Open'] <= sign * spec['quote'] and b['Close'] > highest for b in signed[first:at + 1]
            ):
                kinds['renewed_pressure_after_three_deep_retests'] = spec

    return dict(branches=kinds, counts=dict(counts), original_band=reading['band'],
                original_retests=born, reset_markers=native['releases'], window=[a, z],
                open_clear=armed, launch=first,
                previous_close=sign * signed[first - 1]['Close'],
                launch_open=sign * signed[first]['Open'], terminal=sign * signed[at]['Close'])


def run():
    path = SAME.parent / '开发退回核心.json'
    recorded = scope.read(path)
    assert recorded['code'] == scope.sha(SAME) and recorded['scope'] == scope.sha(scope.ACTIVE)
    cases, counts = {}, Counter()
    for row, p, reading in state['rows']('development'):
        if p['grades']['pt'] != 'A' or p['grades']['dl'] != 'S' or not reading:
            continue
        i, market = row['id'], row['dataset']
        prior = recorded['cases'].get(i)
        scan = observed(market, p, reading, prior['evidence'] if prior is not None else None)
        pt = next((c for c in row['reference']['cells'] if c['dim'] == 'pt'
                   and (c['at'], c['side'], c['input_sha']) == guard['point'](p)), None)
        label = pt['reference'] if pt and guard['record'](row['reference'], p)['prefix']['dl'] else None
        counts['A_or_other/' + str(label)] += 1
        if scan is None:
            continue
        counts['has_in_window_triple/' + str(label)] += 1
        for mode in scan['counts']:
            counts[mode + '/' + str(label)] += 1
        for mode in scan['branches']:
            counts[mode + '/' + str(label)] += 1
        if scan['branches'] or label == 'S':
            print(market['symbol'], label, scan, flush=True)
        cases[i] = dict(symbol=market['symbol'], ref=label, market=scope.scope.digest(market), proof=scan)
    scope.save_once(HERE / '开发S双路径证据.json', dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
        code={str(p): scope.sha(p) for p in (Path(__file__), SOURCE, SAME)}, source=scope.sha(path),
        counts=dict(counts), cases=cases))
    print(dict(counts), flush=True)


if __name__ == '__main__':
    run()

