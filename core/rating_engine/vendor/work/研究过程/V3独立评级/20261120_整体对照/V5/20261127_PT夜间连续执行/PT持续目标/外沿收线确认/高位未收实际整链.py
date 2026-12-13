"""Use true outer tests to detect a clearance confined to the native band."""
from collections import Counter
from pathlib import Path
from statistics import median
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
SOURCE = TARGET / '缺口外沿独立试价/研究库候选入口.py'
MARKET = TARGET / '早段端点归属/早窗取证.py'
THROUGH = TARGET / '实体穿回再验/实际门禁.py'
state, chart, pipeline = (runpy.run_path(str(p)) for p in (SOURCE, MARKET, THROUGH))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))


def evidence(data, p, reading):
    at, side, fingerprint = guard['point'](p)
    first, last = reading['prelaunch']
    launch = reading['launch']
    context = chart['Context'].freeze(data, at, side)
    assert chart['digest'](context.dataset) == fingerprint
    bars = chart['normalize'](context.dataset['bars'], side)
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * x for x in reading['band'])
    terminal = bars[-1]
    if not terminal['Open'] <= lo <= hi < terminal['Close']:
        return None
    unit = median(c['High'] - c['Low'] for c in bars[max(first, last - 63):last + 1])
    if unit <= 0:
        return None
    episode = chart['measure'](bars[first:last + 1], (lo, hi), unit)
    current = chart['NOW'](episode)
    outer = [(first + r['peak'], bars[first + r['peak']]['High'], first + r['away'])
             for r in current if bars[first + r['peak']]['High'] > terminal['Close']]
    highest = max(c['High'] for c in bars[launch:])
    if len(outer) < 2 or not min(item[1] for item in outer) <= highest < max(item[1] for item in outer):
        return None
    return dict(window=[first, last], selected_band=reading['band'],
                true_outer_tests=[dict(peak=k, quote=sign * price, departed=away) for k, price, away in outer],
                terminal=dict(entry=at, open=sign * terminal['Open'], settlement=sign * terminal['Close'],
                              furthest_actual=sign * highest))


def run(role):
    assert role in ('development', 'validation')
    native = pipeline['NATIVE']
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                sources={str(p): scope.sha(p) for p in (Path(__file__), BASE, MARKET, SOURCE, THROUGH, native)})
    pin = HERE / '体过带未过高位封存.json'
    if role == 'development':
        scope.save_once(pin, lock)
    else:
        assert scope.read(pin) == lock and scope.read(HERE / 'development高位未收整链.json')['passes']

    before, refs, candidates, results, queued = {}, {}, {}, {}, []
    directory = HERE / '逐例回执' / role
    directory.mkdir(exist_ok=True, parents=True)
    for row, p, reading in state['rows'](role):
        i, data = row['id'], row['dataset']
        before[i], refs[i] = p, row['reference']
        if p['grades']['dl'] != 'S' or p['grades']['pt'] != 'A' or not reading:
            continue
        model = evidence(data, p, reading)
        if not model:
            continue
        identity = scope.scope.digest(data)
        candidates[i] = dict(symbol=data['symbol'], evidence=model, input=identity)
        original = pipeline['OLD_RECEIPTS'] / (i + '.json')
        cached = pipeline['verified_prior'](original, p, identity)
        path = directory / (i + '.json')
        record = dict(seal=lock, input=identity, evidence=model)
        if cached:
            scope.save_once(path, dict(record, result=cached, reused=scope.sha(original)))
            results[i] = cached
        else:
            queued.append((i, path, record, dict(market=data, baseline=dict(previous=p, grade='B'))))

    print(role, len(candidates), 'candidates and', len(queued), 'new actual runs', flush=True)
    if queued:
        with subprocess.Popen([sys.executable, '-I', '-B', str(native), 'worker'],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            for i, path, record, request in queued:
                child.stdin.write(json.dumps(request, allow_nan=False) + '\n')
                child.stdin.flush()
                line = child.stdout.readline()
                if not line:
                    raise RuntimeError('Missing actual sealed grade for ' + i)
                results[i] = json.loads(line)
                scope.save_once(path, dict(record, result=results[i]))
            child.stdin.close()
            assert child.wait(timeout=25) == 0

    changes = {}
    for i, proof in results.items():
        q = proof['prediction']
        assert guard['point'](q) == guard['point'](before[i])
        assert all(q['grades'][k] == before[i]['grades'][k] for k in ('dl', 'lk'))
        if q != before[i]:
            assert q['grades']['pt'] == 'B' and all(proof['checks'].values())
            changes[i] = q
    a, b = (guard['score'](s, refs) for s in (before, {**before, **changes}))
    assert a == scope.read(BASE)['role_scores'][role]['candidate']
    correct_losses = sum(guard['record'](refs[i], before[i])['prefix'].get('pt', False)
                         and not guard['record'](refs[i], new)['prefix'].get('pt') for i, new in changes.items())
    passes = not correct_losses and b['whole']['correct'] >= a['whole']['correct']
    scope.save_once(HERE / (role + '高位未收整链.json'), dict(role=role, seal=lock, candidates=candidates,
        proof_files={i: scope.sha(directory / (i + '.json')) for i in results}, baseline=a,
        candidate=b, changed=changes, passes=passes))
    print(role, 'scores', [(x['prefix']['pt']['correct'], x['whole']['correct']) for x in (a, b)],
          'passes', passes, flush=True)


if __name__ == '__main__':
    run(sys.argv[1])

