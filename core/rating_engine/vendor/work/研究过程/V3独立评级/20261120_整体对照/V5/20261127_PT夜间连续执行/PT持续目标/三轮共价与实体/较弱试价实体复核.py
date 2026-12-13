"""Separate three strong observed tests from weaker tests at an unrelated quote."""
from collections import Counter
from pathlib import Path
from statistics import median
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
PREVIOUS = HERE / '价位与启动整链.py'
stage = runpy.run_path(str(PREVIOUS))
scope, guard, proof = (stage[k] for k in ('scope', 'guard', 'proof'))
BASE = TARGET / '研究库完整增量-launch-retest.json'


def rows(role):
    previous = scope.read(BASE)
    path = HERE / (role + '价位与启动整链.json')
    assert previous['checkpoint_improved'] and scope.sha(path) == previous['proof_files'][role]
    changes = scope.read(path)['changed']
    for row, p, reading in stage['state']['rows'](role):
        i = row['id']
        yield row, changes.get(i, p), None if i in changes else reading


def market_evidence(market, p, reading):
    at, side, _ = guard['point'](p)
    start, end = reading['prelaunch']
    assert start < end < reading['launch'] <= at
    bars = proof['normalize'](market['bars'][:at + 1], side)
    candles = bars[start:end + 1]
    scale = median(b['High'] - b['Low'] for b in candles[-64:])
    if scale <= 0:
        return None
    sign = 1 if side == 'long' else -1
    band = sorted(sign * q for q in reading['band'])
    joined = proof['current'](proof['measure'](candles, band, scale))
    if len(joined) < 3:
        return None

    def extreme(event):
        return candles[event['peak']]['High']

    largest = sorted(joined, key=lambda event: (-extreme(event), event['peak']))[:3]
    early, middle, latest = sorted(largest, key=lambda event: event['peak'])
    quote = extreme(latest)
    older = (early, middle)
    if not all(quote < extreme(q) for q in older):
        return None

    moves = [[start + k for k in range(q['first'], q['away'])
              if candles[k]['Open'] < quote < candles[k]['Close']] for q in older]
    if not all(moves):
        return None
    return dict(window=[start, end], native_band=reading['band'], weaker_confirmed_quote=quote * sign,
                stronger_visits=[start + q['peak'] for q in older], weaker_visit=start + latest['peak'],
                stronger_quotes=[extreme(q) * sign for q in older], crossed_once_in_each_older_trial=moves,
                original_visits=[start + q['peak'] for q in joined])


def run(role):
    assert role in ('development', 'validation')
    paths = (Path(__file__), PREVIOUS, BASE, stage['FACTS'], stage['NATIVE'])
    seal = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                code={str(p): scope.sha(p) for p in paths})
    lock_path = HERE / '两轮实体在弱价之外封存.json'
    if role == 'development':
        scope.save_once(lock_path, seal)
    else:
        assert scope.read(lock_path) == seal and scope.read(HERE / 'development弱价复测整链.json')['advance']

    previous, truth, offered, jobs = {}, {}, {}, []
    by_ref = Counter()
    for row, prediction, reading in rows(role):
        i, market = row['id'], row['dataset']
        previous[i], truth[i] = prediction, row['reference']
        if not reading or prediction['grades']['pt'] != 'A' or prediction['grades']['dl'] != 'S':
            continue
        proposal = market_evidence(market, prediction, reading)
        if not proposal:
            continue
        pt = next((q for q in row['reference']['cells'] if q['dim'] == 'pt' and guard['point'](prediction)
                   == (q['at'], q['side'], q['input_sha'])), None)
        target = pt['reference'] if pt and guard['record'](row['reference'], prediction)['prefix']['dl'] else None
        by_ref[str(target)] += 1
        offered[i] = dict(symbol=market['symbol'], target=target, witness=proposal, market=scope.scope.digest(market))
        jobs.append((i, dict(market=market, baseline=dict(previous=prediction, grade='B'))))

    print(role, 'candidates by reference', dict(by_ref), [x['symbol'] for x in offered.values()], flush=True)
    receipts, overrides = {}, {}
    if jobs:
        cmd = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), 'worker']
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            for i, packet in jobs:
                child.stdin.write(json.dumps(packet, allow_nan=False) + '\n')
                child.stdin.flush()
                line = child.stdout.readline()
                if not line:
                    raise RuntimeError(f'No live grade at fixed input {i}')
                result = json.loads(line)
                receipts[i] = result
                pred = result['prediction']
                incumbent = previous[i]
                assert guard['point'](pred) == guard['point'](incumbent)
                assert all(pred['grades'][k] == incumbent['grades'][k] for k in ('dl', 'lk'))
                if all(result['checks'].values()) and pred != incumbent:
                    overrides[i] = pred
                print(offered[i]['symbol'], pred['grades']['pt'], result['checks'], flush=True)
            child.stdin.close()
            assert child.wait(timeout=25) == 0

    b, c = (guard['score'](p, truth) for p in (previous, {**previous, **overrides}))
    assert b == scope.read(BASE)['role_scores'][role]['candidate']
    advance = (c['prefix']['pt']['correct'] > b['prefix']['pt']['correct']
               and c['whole']['correct'] >= b['whole']['correct']
               and not (by_ref['None'] or by_ref['A']))
    scope.save_once(HERE / (role + '弱价复测整链.json'),
                    dict(role=role, seal=seal, counts=dict(by_ref), baseline=b, candidate=c,
                         advance=advance, changed=overrides, proposed=offered, receipts=receipts))
    print(role, b['prefix']['pt']['correct'], c['prefix']['pt']['correct'],
          b['whole']['correct'], c['whole']['correct'], 'advance', advance, flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['worker']:
        core = stage['native']['worker']
        with patch.object(core, 'fixed_case', stage['intervention']):
            core.worker()
    else:
        run(sys.argv[1])

