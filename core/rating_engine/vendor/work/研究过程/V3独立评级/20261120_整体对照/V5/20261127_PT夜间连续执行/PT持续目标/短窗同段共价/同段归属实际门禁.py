"""Keep the confirmed old level when the new probes stayed inside the same range."""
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


rating = runpy.run_path(str(HERE / '同价复测实际门禁.py'))


def experiment(request, deps, bank):
    from scripts.v3_benchmark.modular_v5.facts import plain

    packet = request['baseline']
    p = packet['incumbent']
    proof = packet['proof']
    a, z = proof['parent']
    at, side, digest = guard['point'](p)
    footprint = deps.Context.freeze(request['market'], at, side)
    assert deps.digest(footprint.dataset) == digest
    native = deps.membership.measure
    accepted = []

    def verify(bars, begin, end, band, unit):
        result = native(bars, begin, end, band, unit)
        if (side != 'long' or not result or not result['flag'] or [begin, end] != [a, z]
            or list(band) != proof['band'] or result['confirmed_old'] < 3):
            return result
        assert list(bars[:at + 1]) == footprint.dataset['bars']
        boundary = result['left']
        older_start = a + packet['offer']['events'][0]['away']
        if boundary is None or not older_start < boundary <= end:
            return result
        old_floor = min(q['Low'] for q in bars[older_start:boundary])
        new_floor = min(q['Low'] for q in bars[boundary:end + 1])
        peaks = [q['peak'] for q in result['lower_probes']]
        inward_test = min(bars[k]['High'] for k in peaks)
        actual = [k for k in range(proof['launch'], at + 1)
                  if bars[k]['Open'] <= inward_test < band[0] < bars[k]['Close']]
        if new_floor < old_floor or not actual or bars[at]['Close'] <= band[1]:
            return result
        accepted.append(dict(prior_membership=result, old_floor=old_floor, later_floor=new_floor,
                             same_body_passage=actual))
        return {**result, 'flag': False}

    with patch.object(deps.membership, 'measure', verify):
        observed = rating['experiment'](request, deps, bank)
    return plain({**observed, 'prediction': observed['prediction'] if accepted else p,
                  'adopted': bool(observed['adopted'] and accepted), 'membership': accepted})


def run(role):
    assert role in ('development', 'validation')
    catalogue = HERE / (role + '不足90同价事实.json')
    report = scope.read(catalogue)
    exploratory = scope.read(HERE / (role + '短窗共价整链.json'))
    assert report['cases'].keys() == exploratory['runtime'].keys()
    assert not exploratory['changed'] and exploratory['passes']
    schedule = scope.read(HERE / '不足90窗事实封存.json')
    assert report['seal'] == schedule and schedule['code'][str(PREFLIGHT)] == scope.sha(PREFLIGHT)
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                manifest=scope.sha(HERE / '不足90窗事实封存.json'), code=scope.sha(Path(__file__)),
                rating_control=scope.sha(HERE / '同价复测实际门禁.py'))
    if role == 'development':
        scope.save_once(HERE / '旧位同体穿越封存.json', lock)
    else:
        assert scope.read(HERE / '旧位同体穿越封存.json') == lock
        assert scope.read(HERE / 'development短窗归属整链.json')['passes']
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
    scope.save_once(HERE / (role + '短窗归属整链.json'), dict(role=role, seal=lock, fact_sha=scope.sha(catalogue),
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
