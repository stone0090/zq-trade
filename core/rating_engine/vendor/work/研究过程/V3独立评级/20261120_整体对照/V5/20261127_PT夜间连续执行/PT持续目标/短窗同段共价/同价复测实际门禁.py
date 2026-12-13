"""Test a multi-window price witness in the pinned native PT decision."""
from pathlib import Path
from statistics import median
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
PREFLIGHT = HERE / '市场同价补窗.py'
fixture = runpy.run_path(str(PREFLIGHT))
state, scope, guard, BASE = (fixture[k] for k in ('state', 'scope', 'guard', 'BASE'))
engine = runpy.run_path(str(fixture['ENGINE']))
OLD = TARGET / '窗口主动回溯/真实回执'


def experiment(request, deps, bank):
    from scripts.v3_benchmark.modular_v5 import pt_policy
    from scripts.v3_benchmark.modular_v5.facts import plain

    m = request['market']
    packet = request['baseline']
    incumbent = packet['incumbent']
    at, side, fingerprint = guard['point'](incumbent)
    proof = packet['proof']
    offer = packet['offer']
    assert proof['parent'] == offer['span']
    assert proof['pivots'] == [proof['parent'][0] + e['peak'] for e in offer['events']]
    assert proof and proof['launch'] == packet['old_reading']['launch']
    ctx = deps.Context.freeze(m, at, side)
    assert deps.digest(ctx.dataset) == fingerprint
    signed = {**ctx.dataset, 'bars': fixture['phase']['normalize'](ctx.dataset['bars'], side)}
    intended = fingerprint if side == 'long' else deps.digest(signed)

    original = pt_policy.verified_reactions
    original_evidence = pt_policy.evidence
    original_extract = engine['option_replay']['extract']
    accepted = []
    armed = False

    def extract(*args, **kwargs):
        nonlocal armed
        result = original_extract(*args, **kwargs)
        armed = True
        return result

    def bound(data, key):
        if (armed and pt_policy.evidence is not original_evidence and key == f'{at}_long'
            and deps.digest(deps.Context.freeze(data, at, 'long').dataset) == intended):
            accepted.append(proof)
            return proof
        return original(data, key)

    with patch.dict(engine['option_replay'], {'extract': extract}), patch.object(pt_policy, 'verified_reactions', bound):
        result = engine['experiment'](request, deps, bank)
    native = result['prediction']
    admissible = bool(accepted and result['reason'] == 'measured')
    assert guard['point'](native) == guard['point'](incumbent)
    assert all(native['grades'][d] == incumbent['grades'][d] for d in ('dl', 'lk'))
    return plain(dict(prediction=native if admissible else incumbent,
                      native=result, observed_witness=accepted, adopted=admissible))


def run(role):
    assert role in ('development', 'validation')
    catalogue = HERE / (role + '不足90同价事实.json')
    report = scope.read(catalogue)
    schedule = scope.read(HERE / '不足90窗事实封存.json')
    assert report['seal'] == schedule and schedule['code'][str(PREFLIGHT)] == scope.sha(PREFLIGHT)
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                manifest=scope.sha(HERE / '不足90窗事实封存.json'), code=scope.sha(Path(__file__)))
    if role == 'development':
        scope.save_once(HERE / '不足90真实回执封存.json', lock)
    else:
        assert scope.read(HERE / '不足90真实回执封存.json') == lock
        assert scope.read(HERE / 'development短窗共价整链.json')['passes']
    old, labels, queue = {}, {}, []
    for row, p, reading in state['rows'](role):
        i, data = row['id'], row['dataset']
        old[i], labels[i] = p, row['reference']
        claim = report['cases'].get(i)
        if claim is None:
            continue
        assert scope.scope.digest(data) == claim['market']
        offer, proof = (claim['candidate'][k] for k in ('offer', 'proof'))
        frame = fixture['phase']['normalize'](data['bars'][offer['span'][0]:offer['span'][1] + 1], p['direction'])
        unit = median(r['High'] - r['Low'] for r in frame[-64:])
        assert unit > 0
        verified = {**offer, 'weakest_retreat': min(
            (frame[e['peak']]['High'] - frame[e['away']]['Close']) / unit for e in offer['events'])}
        archive = OLD / role / (i + '.json')
        prior = None
        if archive.is_file():
            cached = scope.read(archive)
            if (cached['market'] == claim['market'] and cached['result']['prediction'] == p
                    and all(verified[k] == cached['offer'][k] for k in verified)):
                prior = dict(file=scope.sha(archive), probability=cached['result']['trace'][-1]['probability_B'])
        packet = dict(published=row['published'], incumbent=p, old_reading=reading,
                      offer=verified, view=offer['span'], proof=proof)
        queue.append((i, claim, dict(market=data, baseline=packet), prior))

    actual, changed = {}, {}
    print(role, 'queued', len(queue), flush=True)
    if queue:
        cmd = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), 'worker']
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            for i, claim, request, prior in queue:
                child.stdin.write(json.dumps(request, allow_nan=False) + '\n')
                child.stdin.flush()
                line = child.stdout.readline()
                if not line:
                    raise RuntimeError('No actual fixed-entry result for ' + i)
                result = json.loads(line)
                q = result['prediction']
                assert guard['point'](old[i]) == guard['point'](q)
                assert all(q['grades'][k] == old[i]['grades'][k] for k in ('dl', 'lk'))
                if prior and result['adopted']:
                    assert abs(result['native']['trace'][-1]['probability_B'] - prior['probability']) < 1e-10
                if q != old[i]:
                    changed[i] = q
                actual[i] = dict(result=result, parity_reference=prior, market=claim['market'])
                print(role, claim['symbol'], q['grades']['pt'], result['adopted'], flush=True)
            child.stdin.close()
            assert child.wait(timeout=25) == 0

    a, b = (guard['score'](r, labels) for r in (old, {**old, **changed}))
    assert a == scope.read(BASE)['role_scores'][role]['candidate']
    no_lost = all(not guard['record'](labels[i], old[i])['prefix'].get('pt')
                  or guard['record'](labels[i], p)['prefix'].get('pt') for i, p in changed.items())
    passes = (no_lost and b['prefix']['pt']['correct'] >= a['prefix']['pt']['correct']
              and b['whole']['correct'] >= a['whole']['correct'])
    scope.save_once(HERE / (role + '短窗共价整链.json'), dict(role=role, seal=lock, fact_sha=scope.sha(catalogue),
        baseline=a, candidate=b, changed=changed, runtime=actual, passes=passes))
    print(role, a['prefix']['pt']['correct'], b['prefix']['pt']['correct'],
          a['whole']['correct'], b['whole']['correct'], 'passes', passes, flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['worker']:
        core = engine['core']
        with patch.object(core, 'fixed_case', experiment):
            core.worker()
    else:
        run(sys.argv[1])
