"""Measure a qualified historical PT while a returned range is still waiting."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
SOURCE = TARGET / 'S档分时与重建/研究库候选入口.py'
RETURN = TARGET / '穿越后恢复/开发验证.py'
GEOMETRY = TARGET / '三轮水平线可达/开发扫描.py'
state, restart, grade = (runpy.run_path(str(p)) for p in (SOURCE, RETURN, GEOMETRY))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))
normalize, measure = (restart[k] for k in ('normalize', 'measure'))


def evidence(market, p, reading):
    a, z = reading['prelaunch']
    at, side, _ = guard['point'](p)
    at_launch = reading['launch']
    assert a < z < at_launch <= at
    source = market['bars'][:at + 1]
    proof = restart['witness'](source, side, reading)
    if not proof or len(proof['old_reactions']) < 3 or len(proof['new_reactions']) != 1:
        return None
    if proof['late_reaction_unfinished']:
        return None
    signed = normalize(source, side)
    unit = median(b['High'] - b['Low'] for b in signed[max(a, z - 63):z + 1])
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * q for q in reading['band'])
    attempt = [k for k in range(at_launch, at + 1) if signed[k]['High'] >= lo]
    verdict = dict(original_band=reading['band'], history=proof, launch=at_launch,
                    current_attempt=attempt, recent_extreme=sign * max(b['High'] for b in signed[at_launch:]),
                    terminal_close=sign * signed[-1]['Close'], historical_common_line=None, admit=False)
    if unit <= 0:
        return verdict

    original = measure(signed[a:z + 1], (lo, hi), unit)
    last_clear = original['releases'][-1]['start'] + a
    assert last_clear < proof['out_confirmed']
    older = signed[a:last_clear]
    new_start = proof['returned'] + 1
    continued = signed[new_start:z + 1]
    original_older = measure(older, (lo, hi), unit)
    old_events = grade['current'](original_older)
    past_marks = {k: i for i, e in enumerate(old_events) if a + e['peak'] in proof['old_reactions']
                  for k in e['contacts']}
    points, cells = grade['point_cells'](older, lo, hi, unit)
    shared = {}
    for q in sorted(set(points) | {x[2] for x in cells}, key=lambda k: abs(k - (lo + hi) / 2)):
        later = grade['current'](measure(continued, (q, q), unit))
        if len(later) != 1 or proof['new_reactions'][0] - new_start not in later[0]['contacts']:
            continue
        previous = grade['current'](measure(older, (q, q), unit))
        if grade['common_count'](previous, past_marks) < 3:
            continue
        first = next(e['first'] for e in previous if any(k in past_marks for k in e['contacts']))
        if any(x['Close'] > q for x in older[first:]):
            continue
        shared = dict(quote=sign * q, past=[a + e['peak'] for e in previous if
                      any(k in past_marks for k in e['contacts'])],
                      recent=[new_start + later[0]['peak'], new_start + later[0]['away']],
                      historical_window=[a, last_clear - 1],
                      no_new_settlement_beyond=all(x['Close'] < hi for x in continued))
        break

    if shared:
        verdict['historical_common_line'] = shared
        verdict['admit'] = bool(not attempt and shared['no_new_settlement_beyond'])
    return verdict


def run():
    offers, counts = {}, Counter()
    for row, p, reading in state['rows']('development'):
        i, data = row['id'], row['dataset']
        if not reading or p['grades']['pt'] != 'B' or p['grades']['dl'] != 'S':
            continue
        outcome = evidence(data, p, reading)
        pt = next((x for x in row['reference']['cells'] if x['dim'] == 'pt' and
                   (x['at'], x['side'], x['input_sha']) == guard['point'](p)), None)
        target = pt['reference'] if pt and guard['record'](row['reference'], p)['prefix']['dl'] else None
        counts['eligible/' + str(target)] += 1
        if outcome is None:
            continue
        counts['three_then_one/' + str(target)] += 1
        counts['shared_hist_current_quote/' + str(target)] += bool(outcome['historical_common_line'])
        counts['no_new_launch_attempt/' + str(target)] += not bool(outcome['current_attempt'])
        counts['admitted/' + str(target)] += outcome['admit']
        offers[i] = dict(symbol=data['symbol'], label=target, market=scope.scope.digest(data), proof=outcome)
        print(data['symbol'], target, outcome, flush=True)
    scope.save_once(HERE / '开发历史平台与未试价.json', dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
        code={str(p): scope.sha(p) for p in (Path(__file__), SOURCE, GEOMETRY, RETURN)}, counts=dict(counts), cases=offers))
    print(dict(counts), flush=True)


if __name__ == '__main__':
    run()

