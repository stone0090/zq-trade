"""Measure a third PT test without counting either former test twice."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
STATE = TARGET / '三轮共价与实体/研究库候选入口.py'
INNER = TARGET / '只移触价内沿/开发取证.py'
EARLY = TARGET / '实际穿价反推观察起点/开发取证-归属后.py'
state, inside, early = (runpy.run_path(str(path)) for path in (STATE, INNER, EARLY))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))
normalize, measure, retained = (inside[k] for k in ('normalize', 'measure', 'retained'))


def preserve(old, new):
    dominant = [set(e['contacts']) for e in new]
    matches = []
    for event in old:
        match = [k for k, q in enumerate(dominant) if q.intersection(event['contacts'])]
        if len(match) != 1:
            return None
        matches.append(match[0])
    return matches if sorted(set(matches)) == matches else None


def facts(data, p, reading):
    a, z = reading['prelaunch']
    at, side, _ = guard['point'](p)
    first = reading['launch']
    assert a < z < first <= at
    sign = 1 if side == 'long' else -1
    bars = normalize(data['bars'][:at + 1], side)
    frame = bars[a:z + 1]
    unit = median(q['High'] - q['Low'] for q in frame[-64:])
    if unit <= 0:
        return None
    lo, hi = sorted(q * sign for q in reading['band'])
    previous = retained(measure(frame, (lo, hi), unit))
    if len(previous) != 2:
        return None
    preserve_band = inside['find'](data, p, reading)
    terminal = bars[at]['Close']
    opening = bars[first]['Open']
    old_tests = [a + r['peak'] for r in previous]
    body_not_through = None
    late_quote_skip = None

    if preserve_band:
        inner = min(sign * q for q in preserve_band['band'])
        tail = preserve_band['used_added_trial']
        crossed_lower = [k for k in range(first, at + 1)
                         if bars[k]['Open'] <= inner < bars[k]['Close']]
        if crossed_lower and tail > old_tests[-1] and lo < terminal < hi and all(
                q['Close'] < hi for q in bars[first:at + 1]):
            body_not_through = dict(lower_passage=crossed_lower, candidate=preserve_band)

        three = preserve_band['events']
        if (tail < old_tests[-1] and opening < lo and terminal > hi
                and any(q['Open'] <= lo and q['Close'] > hi for q in bars[first:at + 1])):
            printed = {r['High'] for r in frame if bars[first - 1]['Close'] < r['High'] < min(opening, inner)}
            for edge in sorted(printed, reverse=True):
                expanded = retained(measure(frame, (edge, hi), unit))
                if len(expanded) != 4:
                    continue
                match = preserve(three, expanded)
                if match != [0, 1, 2]:
                    continue
                later = expanded[-1]
                if later['first'] <= three[-1]['away'] or any(frame[k]['High'] >= inner for k in later['contacts']):
                    continue
                late_quote_skip = dict(nearest_three=preserve_band, extended_band=sorted((edge * sign, hi * sign)),
                    last_contact=a + later['peak'], last_retreat=a + later['away'],
                    actual_gap=sorted((bars[first - 1]['Close'] * sign, opening * sign)),
                    earlier_peaks=[a + x['peak'] for x in expanded[:3]])
                break
    return dict(window=[a, z], launch=first, old_band=reading['band'], old_tests=old_tests,
            nearest_three=preserve_band, terminal=sign * terminal, opening=sign * opening,
            branches=dict(inner_cross_without_outer_settlement=body_not_through,
                          open_over_later_retest_and_cross_old=late_quote_skip))


def record(role):
    assert role == 'development'
    cases, counts = {}, Counter()
    ranges = scope.read(early['phase']['PAIR_LOCK'])
    for row, p, reading in state['rows'](role):
        if p['grades']['pt'] != 'A' or p['grades']['dl'] != 'S' or not reading:
            continue
        data, i = row['dataset'], row['id']
        result = facts(data, p, reading)
        if not result:
            continue
        source = '|'.join((data['market'], data['symbol'].upper(), row['cluster']))
        earlier = early['nominate'](data, p, reading, ranges['groups'][source])
        pt = next((q for q in row['reference']['cells']
                   if q['dim'] == 'pt' and (q['at'], q['side'], q['input_sha']) == guard['point'](p)), None)
        ref = pt['reference'] if pt and guard['record'](row['reference'], p)['prefix']['dl'] else None
        cases[i] = dict(symbol=data['symbol'], market=scope.scope.digest(data), ref=ref,
                        earlier=earlier, proof=result)
        counts['two/' + str(ref)] += 1
        counts['nominal_expansion/' + str(ref)] += bool(result['nearest_three'])
        counts['earlier/' + str(ref)] += bool(earlier)
        for rule, output in result['branches'].items():
            counts[rule + '/' + str(ref)] += bool(output)
        print(data['symbol'], ref, result['old_tests'],
              {k: bool(v) for k, v in result['branches'].items()}, flush=True)
    scope.save_once(HERE / '开发两轮宽窄对照.json', dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
        code={str(path): scope.sha(path) for path in (Path(__file__), STATE, INNER, EARLY)},
        cases=cases, counts=dict(counts)))
    print(dict(counts),flush=True)


if __name__ == '__main__':
    record('development')

