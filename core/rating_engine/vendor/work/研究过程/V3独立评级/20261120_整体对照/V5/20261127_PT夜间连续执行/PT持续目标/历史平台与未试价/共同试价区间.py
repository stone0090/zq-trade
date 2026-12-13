"""Validate earlier PT band quality using actual traded upper-wick overlaps."""
from collections import Counter
from itertools import combinations, product
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
SOURCE = HERE / '不同阶段同价证据.py'
physical = runpy.run_path(str(SOURCE))
scope, guard, BASE, state = (physical[k] for k in ('scope', 'guard', 'BASE', 'state'))


def market_proof(data, p, reading, phase=None):
    tracked = physical['evidence'](data, p, reading) if phase is None else phase
    if not tracked:
        return None
    a, z = reading['prelaunch']
    at, side, _ = guard['point'](p)
    bars = physical['normalize'](data['bars'][:at + 1], side)
    unit = median(c['High'] - c['Low'] for c in bars[max(a, z - 63):z + 1])
    if unit <= 0:
        return None
    direction = 1 if side == 'long' else -1
    lo, hi = sorted(direction * x for x in reading['band'])
    chronology = physical['measure'](bars[a:z + 1], (lo, hi), unit)
    last_release = chronology['releases'][-1]
    evidence = tracked['history']
    older = set(evidence['old_reactions'])
    later = set(evidence['new_reactions'])
    waves = {}
    for event in chronology['standard']:
        index = event['peak'] + a
        if index not in older | later:
            continue
        intervals = []
        for k in event['contacts']:
            candle = bars[a + k]
            body_top = max(candle['Open'], candle['Close'])
            if candle['High'] <= body_top:
                continue
            lower, upper = max(lo, body_top), min(hi, candle['High'])
            if lower < upper:
                intervals.append((lower, upper))
        waves[index] = intervals

    # Use a real traded interval supported by three distinct closed historical
    # visits and one separate visit after the return. The later visit checks
    # that the historical line is still relevant; it does not inflate its count.
    candidates = []
    for trio in combinations(sorted(older), 3):
        recent = next(iter(later))
        for terms in product(*(waves.get(i, []) for i in (*trio, recent))):
            lower, upper = max(x[0] for x in terms), min(x[1] for x in terms)
            if lower < upper:
                candidates.append((upper - lower, lower, upper, trio, recent))
    conditioned = None
    if candidates:
        _, low, high, trio, recent = max(candidates)
        old_stop = a + last_release['start']
        old_start = min(a + q['first'] for q in chronology['standard'] if a + q['peak'] in trio)
        prior_held = all(c['Close'] <= hi for c in bars[old_start:old_stop])
        recovered_held = all(c['Close'] <= hi for c in bars[evidence['returned'] + 1:z + 1])
        conditioned = dict(traded_shared=sorted((direction * low, direction * high)),
                           historical_episode_peaks=trio, current_confirmed_retest=recent,
                           past_settlements_stayed_in_band=prior_held,
                           returned_settlements_stayed_in_band=recovered_held)
    pre_activation = not tracked['current_attempt']
    admit = bool(pre_activation and conditioned and conditioned['past_settlements_stayed_in_band']
                 and conditioned['returned_settlements_stayed_in_band'])
    return dict(**tracked, wick_overlap=conditioned, still_waiting=pre_activation, grade_historical=admit)


def run():
    audit_file = HERE / '开发历史平台与未试价.json'
    audit = scope.read(audit_file)
    assert audit['base'] == scope.sha(BASE) and audit['code'][str(SOURCE)] == scope.sha(SOURCE)
    cases, counts = {}, Counter()
    for row, p, reading in state['rows']('development'):
        i, data = row['id'], row['dataset']
        known = audit['cases'].get(i)
        if known is None:
            continue
        assert known['market'] == scope.scope.digest(data)
        proof = market_proof(data, p, reading, known['proof'])
        assert proof
        label = known['label']
        counts['traded_overlap/' + str(label)] += bool(proof['wick_overlap'])
        counts['proposal/' + str(label)] += proof['grade_historical']
        cases[i] = dict(symbol=data['symbol'], label=label, market=known['market'],
                        proof={**proof, 'branches': {'hold_verified_historical_PT_before_new_attempt': proof['grade_historical']}})
        print(data['symbol'], label, proof, flush=True)
    scope.save_once(HERE / '开发跨时段影线上沿.json', dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
        code={str(p): scope.sha(p) for p in (Path(__file__), SOURCE)}, source=scope.sha(audit_file),
        cases=cases, counts=dict(counts)))
    print(dict(counts), flush=True)


if __name__ == '__main__':
    run()

