"""Test whether repeated market prices bind the early and late parts of one PT."""
from collections import Counter
from math import isclose
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
SOURCE = TARGET / '实际穿价反推观察起点'
RUNNER = runpy.run_path(str(SOURCE / '接回整链.py'))
engine = runpy.run_path(str(RUNNER['ENGINE']))
model, scope, guard, BASE = (RUNNER[k] for k in ('model', 'scope', 'guard', 'BASE'))


def witness(data, incumbent, quote):
    at, side, fingerprint = guard['point'](incumbent)
    ctx = model['phase']['Context'].freeze(data, at, side)
    assert model['phase']['digest'](ctx.dataset) == fingerprint
    rows = model['normalize'](ctx.dataset['bars'], side)
    sign = 1 if side == 'long' else -1
    band = sorted(sign * p for p in quote['band'])
    lower, _ = band
    left, end = quote['span']
    boundary = quote['preexisting_start']
    visits = [{**event, **{k: left + event[k] for k in ('first', 'peak', 'away')},
               'contacts': [left + k for k in event['contacts']]} for event in quote['events']]
    for event in visits:
        assert left <= event['first'] <= event['peak'] <= event['contacts'][-1] < event['away'] <= end
    earlier = [e for e in visits if e['away'] < boundary]
    later = [e for e in visits if e['first'] >= boundary]
    if not (earlier and later and
            all(isclose(rows[e['peak']]['High'], lower, rel_tol=1e-9, abs_tol=1e-9)
                for e in (earlier[0], later[-1]))):
        return None
    return dict(algorithm='repeat_observed_price_before_and_after_window_boundary',
                band=band, parent=[left, end], launch=end + 1,
                pivots=[e['peak'] for e in visits], events=visits, boundary=boundary,
                repeat_peaks=[earlier[0]['peak'], later[-1]['peak']], anchor=lower)


def experiment(request, deps, bank):
    from scripts.v3_benchmark.modular_v5 import pt_policy
    from scripts.v3_benchmark.modular_v5.facts import plain

    m = request['market']
    packet = request['baseline']
    incumbent = packet['incumbent']
    at, side, fingerprint = guard['point'](incumbent)
    proof = witness(m, incumbent, packet['offer'])
    assert proof and proof['launch'] == packet['old_reading']['launch']
    ctx = deps.Context.freeze(m, at, side)
    assert deps.digest(ctx.dataset) == fingerprint
    signed = {**ctx.dataset, 'bars': model['normalize'](ctx.dataset['bars'], side)}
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
    paths = (Path(__file__), RUNNER['ENGINE'], RUNNER['EVIDENCE'], BASE, model['phase']['PAIR_LOCK'])
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                files={str(p): scope.sha(p) for p in paths})
    seal = HERE / '窗内报价封存.json'
    if role == 'development':
        scope.save_once(seal, lock)
    else:
        assert scope.read(seal) == lock
        assert scope.read(HERE / 'development重复报价整链.json')['advance']

    ranges = scope.read(model['phase']['PAIR_LOCK'])
    baseline, truth, after, receipts = {}, {}, {}, {}
    queue = []
    counts = Counter()
    for row, p, reading in model['rows'](role):
        i, data = row['id'], row['dataset']
        baseline[i], truth[i] = p, row['reference']
        if not reading or p['grades']['pt'] != 'B':
            continue
        source = '|'.join((data['market'], data['symbol'].upper(), row['cluster']))
        view = ranges['groups'][source] if role == 'development' else ranges['full']
        offer = model['nominate'](data, p, reading, view)
        if offer is None:
            continue
        counts['market_crossing'] += 1
        proof = witness(data, p, offer)
        if proof is None:
            continue
        counts['identical_real_price'] += 1
        packet = dict(published=row['published'], incumbent=p, old_reading=reading,
                      offer=offer, view=offer['span'])
        queue.append((i, data['symbol'], dict(market=data, baseline=packet), proof))
    print(role, dict(counts), 'pending real comparisons', len(queue), flush=True)

    if queue:
        command = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), 'worker']
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            for i, symbol, request, proof in queue:
                child.stdin.write(json.dumps(request, allow_nan=False) + '\n')
                child.stdin.flush()
                raw = child.stdout.readline()
                if not raw:
                    raise RuntimeError(f'No actual grade received for {i}')
                measured = json.loads(raw)
                p, q = baseline[i], measured['prediction']
                assert guard['point'](q) == guard['point'](p)
                assert all(q['grades'][d] == p['grades'][d] for d in ('dl', 'lk'))
                after[i] = q
                receipts[i] = dict(symbol=symbol, market=scope.scope.digest(request['market']),
                                    proof=proof, measured=measured)
                print(symbol, p['grades']['pt'], q['grades']['pt'], measured['adopted'], flush=True)
            child.stdin.close()
            if child.wait(timeout=25) != 0:
                raise RuntimeError('Fixed-entry worker failed')

    original, revised = (guard['score'](values, truth) for values in (baseline, {**baseline, **after}))
    assert original == scope.read(BASE)['role_scores'][role]['candidate']
    pt = [x['prefix']['pt']['correct'] for x in (original, revised)]
    whole = [x['whole']['correct'] for x in (original, revised)]
    advance = pt[1] > pt[0] and whole[1] >= whole[0]
    scope.save_once(HERE / (role + '重复报价整链.json'),
                    dict(role=role, seal=lock, counts=dict(counts), baseline=original, candidate=revised,
                         advance=advance, changed={i: q for i, q in after.items() if q != baseline[i]},
                         receipts=receipts))
    print(role, pt, whole, 'advance', advance, flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['worker']:
        core = engine['core']
        with patch.object(core, 'fixed_case', experiment):
            core.worker()
    else:
        run(sys.argv[1])

