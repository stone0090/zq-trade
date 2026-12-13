"""Individually test three observable launch failures without changing any upstream input."""
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
FACTS = HERE / '开发事实.py'
EXTREMES = HERE / '试价极值核对.py'
proof = runpy.run_path(str(FACTS))
extremes = runpy.run_path(str(EXTREMES))
scope, guard, state, BASE = (proof[k] for k in ('scope', 'guard', 'state', 'BASE'))
NATIVE = TARGET / '真实门禁上限/运行.py'
native = runpy.run_path(str(NATIVE))


def classify(market, p, prior, ex):
    at, side, _ = guard['point'](p)
    start = prior['launch']
    bars = proof['normalize'](market['bars'][:at + 1], side)
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * q for q in prior['band'])
    visits = [(k, bars[k]['High']) for k in prior['events']]
    strongest = max(value for _, value in visits)
    latest, last_price = visits[-1]
    terminal = bars[at]['Close']
    earlier_outer = [(k, q) for k, q in visits[:-1] if hi < q < terminal]
    body_crosses_max = [k for k in range(start, at + 1) if bars[k]['Open'] <= strongest < bars[k]['Close']]
    settlement_gap = [k for k in range(start, at + 1)
                      if bars[k - 1]['Close'] < strongest < bars[k]['Open']]
    inside_reversal = []
    if len(visits) >= 4 and visits[-4][1] == strongest:
        inside_reversal = [k for k, _ in visits[-4:]] if all(
            a[1] > b[1] for a, b in zip(visits[-4:-1], visits[-3:], strict=True)) else []

    flags = {
        'late_outer_fork': (prior['traded'] is not None and bool(earlier_outer) and last_price == strongest
                            and ex['flags']['wick_passes_strongest_trial_but_settlement_does_not']),
        'outer_wick_then_open_over': (prior['traded'] is not None and bool(ex['touched']) and bool(settlement_gap)
                         and not body_crosses_max and lo <= strongest <= hi and terminal > strongest
                         and any(k < settlement_gap[0] and bars[k]['Close'] < strongest for k in ex['touched'])),
        'skips_common_line_after_four_shrinking_visits': (prior['supported'] is not None and prior['traded'] is None
                           and bool(inside_reversal) and bool(body_crosses_max)),
    }
    return dict(flags=flags, evidence=dict(latest=latest, earlier_outer=earlier_outer,
                    body_crosses_max=body_crosses_max, settlement_gap=settlement_gap,
                    successive_inward=inside_reversal, trial=prior, extreme=ex))


def intervention(request, deps, bank):
    # The new letter is produced by the market-only classifier before the worker starts.
    return native['intervention'](request, deps, bank)


def run(role):
    assert role in ('development', 'validation')
    paths = (Path(__file__), BASE, FACTS, EXTREMES, NATIVE)
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                code={str(p): scope.sha(p) for p in paths})
    folder = HERE / '真实分档封存.json'
    prior_record = HERE / (role + '条件枚举.json')
    run_receipt = HERE / (role + '价位与启动整链.json')
    archive = scope.read(HERE / '开发分档实体共价.json') if role == 'development' else None
    if archive is not None:
        assert archive['script'] == lock['code'][str(FACTS)] and archive['base'] == scope.sha(BASE)
        scope.save_once(folder, lock)
        admitted_modes = None
    else:
        assert scope.read(folder) == lock
        advance = scope.read(HERE / 'development价位与启动整链.json')
        assert advance['seal'] == lock and advance['advance']
        admitted_modes = set(advance['admitted_modes'])

    baseline, refs, queue, proposals = {}, {}, [], {}
    counts = Counter()
    for row, p, reading in state['rows'](role):
        i, data = row['id'], row['dataset']
        baseline[i], refs[i] = p, row['reference']
        if p['grades']['pt'] != 'A' or p['grades']['dl'] != 'S':
            continue
        if archive is None:
            if reading:
                pr = proof['resolve'](data, p, reading['prelaunch'], reading['band'], reading['launch'])
            else:
                pr = proof['fallback'](data, p)
        else:
            archived = archive['facts'][i]
            assert archived['market'] == scope.scope.digest(data)
            pr = archived['result']
        if pr is None:
            continue
        ex = extremes['evidence'](data, p, pr)
        reading = classify(data, p, pr, ex)
        hit_modes = sorted(name for name, flag in reading['flags'].items()
                           if flag and (admitted_modes is None or name in admitted_modes))
        if not hit_modes:
            continue
        pt = next((x for x in row['reference']['cells'] if x['dim'] == 'pt' and guard['point'](p) ==
                   (x['at'], x['side'], x['input_sha'])), None)
        label = pt['reference'] if pt and guard['record'](row['reference'], p)['prefix']['dl'] else None
        q = dict(reference=label, modes=hit_modes, evidence=reading['evidence'], symbol=data['symbol'],
                 market=scope.scope.digest(data))
        proposals[i] = q
        for mode in hit_modes:
            counts[mode + '/' + str(label)] += 1
        queue.append((i, q, dict(market=data, baseline=dict(previous=p, grade='B'))))
    scope.save_once(prior_record, dict(seal=lock, counts=dict(counts), proposals=proposals, role=role))
    print(role, dict(counts), 'new replays', len(queue), flush=True)

    accepted, records = {}, {}
    if queue:
        cmd = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), 'worker']
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            for i, facts, request in queue:
                child.stdin.write(json.dumps(request, allow_nan=False) + '\n')
                child.stdin.flush()
                line = child.stdout.readline()
                if not line:
                    raise RuntimeError(f'No real fixed-input score for {i}')
                result = json.loads(line)
                old, candidate = baseline[i], result['prediction']
                assert guard['point'](old) == guard['point'](candidate)
                assert all(old['grades'][k] == candidate['grades'][k] for k in ('dl', 'lk'))
                if all(result['checks'].values()) and candidate['grades']['pt'] == 'B':
                    accepted[i] = candidate
                records[i] = result
                print(facts['symbol'], facts['reference'], candidate['grades']['pt'], result['checks'], flush=True)
            child.stdin.close()
            if child.wait(timeout=25) != 0:
                raise RuntimeError('Offline PT runtime failed')
    before = guard['score'](baseline, refs)
    assert before == scope.read(BASE)['role_scores'][role]['candidate']
    scores = {}
    modes = set(mode for item in proposals.values() for mode in item['modes'])
    for mode in sorted(modes):
        deltas = {i: p for i, p in accepted.items() if mode in proposals[i]['modes']}
        after = guard['score']({**baseline, **deltas}, refs)
        scores[mode] = after
    if admitted_modes is None:
        admitted_modes = {mode for mode, score in scores.items()
                          if score['prefix']['pt']['correct'] > before['prefix']['pt']['correct']
                          and score['whole']['correct'] >= before['whole']['correct']
                          and counts[mode + '/A'] == 0 and counts[mode + '/None'] == 0}
    selected = {i: q for i, q in accepted.items() if admitted_modes.intersection(proposals[i]['modes'])}
    after = guard['score']({**baseline, **selected}, refs)
    advance = (after['prefix']['pt']['correct'] > before['prefix']['pt']['correct']
               and after['whole']['correct'] >= before['whole']['correct'])
    scope.save_once(run_receipt, dict(seal=lock, role=role, admitted_modes=sorted(admitted_modes),
                    counts=dict(counts), baseline=before, candidate=after, changed=selected,
                    advance=advance, mode_scores=scores, proposal_file=scope.sha(prior_record), runtime=records))
    print(role, 'admitted', sorted(admitted_modes), [(p['prefix']['pt']['correct'], p['whole']['correct'])
                for p in (before, after)], flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['worker']:
        core = native['worker']
        with patch.object(core, 'fixed_case', intervention):
            core.worker()
    else:
        run(sys.argv[1])

