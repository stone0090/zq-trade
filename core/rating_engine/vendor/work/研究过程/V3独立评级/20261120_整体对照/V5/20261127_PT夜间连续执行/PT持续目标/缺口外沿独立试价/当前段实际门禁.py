"""Replay C only when the skipped level was still present in the active PT window."""
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
MEASURE = HERE / '跳空与同价计数.py'
facts = runpy.run_path(str(MEASURE))
scope, guard, BASE, state = (facts[k] for k in ('scope', 'guard', 'BASE', 'state'))
pipeline = runpy.run_path(str(TARGET / 'C档两轮新位/接回整链.py'))


def selected(proof):
    if not any(proof['branches'].values()):
        return None
    first, last = proof['window']
    best = next((level for level in proof['candidate_levels']
                 if len(level['supports']) >= 2 and any(first <= k <= last for k in level['peaks'])), None)
    return {**proof, 'selected_live_level': best} if best else None


def run(role):
    assert role in ('development', 'validation')
    diagnostic = HERE / (role + '缺口两轮证据.json')
    observed = scope.read(diagnostic)
    repo_lock = scope.read(HERE / '缺口两轮封存.json')
    assert observed['seal'] == repo_lock and repo_lock['paths'][str(MEASURE)] == scope.sha(MEASURE)
    lock = dict(scope=scope.sha(scope.ACTIVE), base=scope.sha(BASE), code=scope.sha(Path(__file__)),
                proof_code=scope.sha(MEASURE), measurement=scope.sha(HERE / '缺口两轮封存.json'),
                engine=scope.sha(pipeline['ENGINE']))
    pin = HERE / '缺口当前段规则封存.json'
    if role == 'development':
        scope.save_once(pin, lock)
    else:
        assert scope.read(pin) == lock and scope.read(HERE / 'development缺口两轮整链.json')['passes']

    folder = HERE / '固定门禁' / role
    folder.mkdir(exist_ok=True, parents=True)
    cases, rejected, selected_items = {}, {}, {}
    for row, p, reading in state['rows'](role):
        i, market = row['id'], row['dataset']
        item = dict(row=row, before=p, chosen=False)
        record = observed['cases'].get(i)
        if record and any(record['proof']['branches'].values()):
            assert p['grades']['dl'] == 'S' and p['grades']['pt'] in ('A', 'B') and reading
            assert record['market'] == scope.scope.digest(market)
            proof = selected(record['proof'])
            if proof:
                item.update(chosen=True, path=folder / (i + '.json'),
                            report=dict(manifest=lock, market=record['market'], proof=proof))
                selected_items[i] = dict(symbol=market['symbol'], level=proof['selected_live_level'])
            else:
                rejected[i] = dict(symbol=market['symbol'], reason='both tests had ended before the active window')
        cases[i] = item

    traces = pipeline['execute'](cases)
    old = {i: item['before'] for i, item in cases.items()}
    refs = {i: item['row']['reference'] for i, item in cases.items()}
    changed = {}
    for i, route in traces.items():
        q = route['prediction']
        assert guard['point'](q) == guard['point'](old[i])
        assert all(q['grades'][d] == old[i]['grades'][d] for d in ('dl', 'lk'))
        if q != old[i]:
            assert q['grades']['pt'] == 'C' and all(route['checks'].values())
            changed[i] = q

    a, b = (guard['score'](r, refs) for r in (old, {**old, **changed}))
    assert a == scope.read(BASE)['role_scores'][role]['candidate']
    no_lost = all(not guard['record'](refs[i], old[i])['prefix'].get('pt')
                  or guard['record'](refs[i], q)['prefix'].get('pt') for i, q in changed.items())
    passes = (no_lost and b['prefix']['pt']['correct'] >= a['prefix']['pt']['correct']
              and b['whole']['correct'] >= a['whole']['correct'])
    scope.save_once(HERE / (role + '缺口两轮整链.json'), dict(role=role, seal=lock,
        facts=scope.sha(diagnostic), baseline=a, candidate=b, changed=changed, passes=passes,
        non_current=rejected, selected=selected_items,
        proof_files={i: scope.sha(folder / (i + '.json')) for i in traces}))
    print(role, 'selected', selected_items, 'rejected', rejected, 'scores',
          [(x['prefix']['pt']['correct'], x['whole']['correct']) for x in (a, b)], 'passes', passes, flush=True)


if __name__ == '__main__':
    run(sys.argv[1])

