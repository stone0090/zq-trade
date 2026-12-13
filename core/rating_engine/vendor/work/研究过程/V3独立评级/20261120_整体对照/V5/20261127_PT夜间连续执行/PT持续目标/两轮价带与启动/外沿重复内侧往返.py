"""Detect repeated wicks at an outer level that the late inner visits did not retest."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
EARLIER = HERE / '开发试价归属.py'
RUNNER = HERE / '实际整链.py'
GEOMETRY = TARGET / '三轮共价与实体/开发事实.py'
probe, family = (runpy.run_path(str(p)) for p in (EARLIER, GEOMETRY))
scope, guard = (probe[k] for k in ('scope', 'guard'))
BASE = TARGET / '研究库完整增量-two-retests.json'


def rows(role):
    path = HERE / (role + '两次试价整链.json')
    checkpoint = scope.read(BASE)
    assert checkpoint['checkpoint_improved'] and scope.sha(path) == checkpoint['proof_files'][role]
    changed = scope.read(path)['changed']
    for row, p, reading in probe['state']['rows'](role):
        i = row['id']
        yield row, changed.get(i, p), None if i in changed else reading


def get(data, p, reading, no_common=None):
    begin, end = reading['prelaunch']
    at, side, _ = guard['point'](p)
    bars = probe['normalize'](data['bars'][:at + 1], side)
    frame = bars[begin:end + 1]
    unit = median(q['High'] - q['Low'] for q in frame[-64:])
    if unit <= 0:
        return None
    sign = 1 if side == 'long' else -1
    inner, outer = sorted(sign * x for x in reading['band'])
    observed = probe['retained'](probe['measure'](frame, (inner, outer), unit))
    if len(observed) < 4:
        return None
    external = max(observed, key=lambda event: frame[event['peak']]['High'])
    levels = frame[external['peak']]['High']
    if levels <= outer or not (observed[-3] is external):
        return None

    ties = [i for i in external['contacts'] if frame[i]['High'] == levels]
    repeated = [(a, b) for a, b in zip(ties, ties[1:]) if a + 1 == b]
    exit_close = frame[external['away']]['Close']
    tail = observed[-2:]
    # Both late tests and their departures remained inside the earlier
    # response. Neither traded back to the outer price or below its exit.
    inside = all(max(frame[k]['High'] for k in event['contacts']) <= outer and
                 min(frame[k]['Low'] for k in range(event['first'], event['away'] + 1)) > exit_close
                 for event in tail)
    if not repeated or not inside:
        return None
    if no_common is None:
        full = family['resolve'](data, p, [begin, end], reading['band'], reading['launch'])
        no_common = full is not None and full['supported'] is None
    if not no_common:
        return None
    return dict(band=reading['band'], window=[begin, end], outer=levels * sign,
                outer_test=begin + external['peak'], same_visit_pair=[begin + k for k in repeated[0]],
                response_exit=[begin + external['away'], exit_close * sign],
                inner_visits=[dict(at=begin + event['peak'], away=begin + event['away'],
                    quote=frame[event['peak']]['High'] * sign) for event in tail],
                no_same_quote_with_three_closed_tests=True)


def run():
    family_archive = GEOMETRY.parent / '开发分档实体共价.json'
    catalogue = scope.read(family_archive)
    assert catalogue['script'] == scope.sha(GEOMETRY)
    cases, counters = {}, Counter()
    for row, p, reading in rows('development'):
        if not reading or p['grades']['pt'] != 'A' or p['grades']['dl'] != 'S':
            continue
        i, data = row['id'], row['dataset']
        case = catalogue['facts'].get(i)
        flag = None
        if case is not None:
            assert case['market'] == scope.scope.digest(data)
            flag = case['disposition'] == 'no_common_price'
        found = get(data, p, reading, flag)
        if not found:
            continue
        pt = next((q for q in row['reference']['cells'] if q['dim'] == 'pt'
                   and (q['at'], q['side'], q['input_sha']) == guard['point'](p)), None)
        ref = pt['reference'] if pt and guard['record'](row['reference'], p)['prefix']['dl'] else None
        counters[str(ref)] += 1
        cases[i] = dict(symbol=data['symbol'], market=scope.scope.digest(data), reference=ref,
                        disposition=found)
        print(data['symbol'], ref, found, flush=True)
    scope.save_once(HERE / '外沿重复内侧两轮开发.json', dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
        source=scope.sha(Path(__file__)), geometry=scope.sha(family_archive), cases=cases, counts=dict(counters)))
    print(dict(counters), flush=True)


if __name__ == '__main__':
    run()

