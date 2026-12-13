"""Measure the real downstream consequence of correct PT, with frozen automatic inputs."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NIGHT = HERE.parents[1]
BASE = NIGHT / 'PT整库验收/合并候选'
WORKER = BASE.parent / '固定入口试验.py'
spec = spec_from_file_location('pt_worker', WORKER)
worker = module_from_spec(spec)
spec.loader.exec_module(worker)


def with_reference_letters(deps, bank, market, menu, previous, target):
    """Keep a PT intervention scoped to DL-passed evaluations of this entry."""
    point = previous['bar'], previous['direction']
    base_gate = deps.joint.gated
    outer = deps.membership.outer_clock.predict
    trace = []

    def gate(grades):
        scoped = grades if grades['dl'] != 'S' else {**grades, 'pt': target}
        result = base_gate(scoped)
        trace.append(dict(stage='gate', input=grades, output=result))
        return result

    def observe(snapshot, bundle):
        review = deps.membership.pt_return_retest.review

        def retain(data, at, side, grades, *args, **kwargs):
            assert (at, side) == point
            assert deps.digest(deps.Context.freeze(data, at, side).dataset) == previous['entry_sha']
            result, details = review(data, at, side, grades, *args, **kwargs)
            if grades['dl'] != 'S' or result['pt'] == target:
                return result, details
            assert grades['pt'] == target, (grades, result)
            trace.append(dict(stage='retain', grades=grades, discarded=result, details=details))
            return grades.copy(), dict(old=target, new=target, study_retain_reference=True)

        with patch.object(deps.membership.pt_return_retest, 'review', retain):
            return outer(snapshot, bundle)

    with ExitStack() as stack:
        stack.enter_context(patch.object(deps.joint, 'gated', gate))
        stack.enter_context(patch.object(deps.membership.outer_clock, 'predict', observe))
        result = deps.at(bank, market, menu, point, previous['grades']['dl'])
    assert trace
    assert all(result[k] == previous[k] for k in ('bar', 'direction', 'entry_sha'))
    assert result['grades']['dl'] == previous['grades']['dl']
    return dict(result=result, effective=result['grades']['pt'] == target, trace=trace)


def intervention(req, deps, bank):
    from scripts.v3_benchmark.modular_v5.facts import plain

    market = req['market']
    old = req['baseline']['previous']
    target = req['baseline']['grade']
    point = old['bar'], old['direction']
    assert deps.digest(deps.Context.freeze(market, *point).dataset) == old['entry_sha']
    assert old['grades']['dl'] == 'S'
    assert target != old['grades']['pt']
    assert target in ('S', 'A', 'B', 'C')
    menu = bank.engine.menu(market)
    control = with_reference_letters(deps, bank, market, menu, old, old['grades']['pt'])
    changed = with_reference_letters(deps, bank, market, menu, old, target)
    result = changed['result']
    assert all(result[k] == old[k] for k in ('bar', 'direction', 'entry_sha'))
    assert result['grades']['dl'] == old['grades']['dl']
    # A negative PT may suppress later steps. Preserve the exact released LK
    # value required by the PT research goal, including on rejected overrides.
    lk_locked = result['grades']['lk'] == old['grades']['lk']
    control_matches = control['effective'] and control['result'] == old
    adopted = lk_locked and control_matches and changed['effective']
    return plain(dict(
        prediction=result if adopted else old,
        control=control['result'],
        unrestricted_result=result,
        checks=dict(parity=control_matches, effective=changed['effective'], lk_locked=lk_locked),
        trace=changed['trace'],
    ))


def read_research():
    guard = runpy.run_path(str(NIGHT / '55_旧库固定分母与DL逐例锁.py'))
    scope = guard['scope']
    rows = guard['rows']()
    partitions = {}
    for row in rows:
        ident = row['id']
        old = scope.read(BASE / row['role'] / (ident + '.json'))['prediction']
        assert guard['point'](old) == guard['point'](row['published'])
        assert all(old['grades'][d] == row['published']['grades'][d] for d in ('dl', 'lk'))
        item = {**row, 'published': old}
        grade = next((c for c in row['reference']['cells'] if c['dim'] == 'pt'), None)
        measured = guard['record'](row['reference'], old)
        if measured['prefix'].get('pt') is False and measured['prefix']['dl']:
            assert grade is not None
            if (grade['at'], grade['side'], grade['input_sha']) == guard['point'](old):
                assert grade['reference'] != old['grades']['pt']
                item['target'] = grade['reference']
        partitions[ident] = item
    assert len(partitions) == 230
    return guard, scope, partitions


def run():
    guard, scope, data = read_research()
    stamp = dict(scope=scope.sha(scope.ACTIVE), experiment=scope.sha(Path(__file__)),
                 worker=scope.sha(WORKER), base=scope.sha(BASE.parent / '研究库230全链核验.json'))
    prior_stamp = {**stamp, 'experiment': scope.sha(HERE / '运行-首轮.py')}
    folder = HERE / '逐例回执'
    folder.mkdir(exist_ok=True)
    queue = []
    for ident, row in data.items():
        if 'target' not in row:
            continue
        path = folder / (ident + '.json')
        old = row['published']
        market = row['dataset']
        market_sha = scope.scope.digest(market)
        if path.exists():
            value = scope.read(path)
            assert value['stamp'] in (stamp, prior_stamp) and value['market_sha'] == market_sha
            assert value['target'] == row['target']
            continue
        packet = dict(market=market, baseline=dict(previous=old, grade=row['target']))
        queue.append((path, packet, market_sha))
    print('Interventions queued', len(queue), flush=True)

    def batch(part):
        if not part:
            return
        with subprocess.Popen(
            [sys.executable, '-I', '-B', str(Path(__file__)), 'worker'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        ) as child:
            try:
                for path, packet, market_sha in part:
                    child.stdin.write(json.dumps(packet, ensure_ascii=False, allow_nan=False) + '\n')
                    child.stdin.flush()
                    answer = child.stdout.readline()
                    if not answer:
                        raise RuntimeError(f'No PT gate receipt for {path.stem}')
                    scope.save_once(path, dict(stamp=stamp, market_sha=market_sha,
                                               target=packet['baseline']['grade'], **json.loads(answer)))
            finally:
                child.stdin.close()
            assert child.wait(timeout=25) == 0

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(batch, (queue[i::4] for i in range(4))))

    predictions = {}
    unrestricted = {}
    counts = Counter()
    cases = {}
    for ident, row in data.items():
        old = predictions[ident] = unrestricted[ident] = row['published']
        if 'target' not in row:
            continue
        receipt = scope.read(folder / (ident + '.json'))
        predictions[ident] = receipt['prediction']
        checks = receipt['checks']
        if checks['effective']:
            unrestricted[ident] = receipt['unrestricted_result']
        pair = old['grades']['pt'] + '→' + receipt['target']
        counts[row['role'], pair, 'attempted'] += 1
        counts[row['role'], pair, 'accepted'] += predictions[ident] != old
        for name, yes in checks.items():
            if not yes:
                counts[row['role'], pair, name + '_failed'] += 1
        cases[ident] = dict(role=row['role'], change=pair, checks=checks,
                            other_dimensions={d:[old['grades'][d], unrestricted[ident]['grades'][d]]
                                              for d in ('lk', 'sf', 'ty', 'dn')
                                              if old['grades'][d] != unrestricted[ident]['grades'][d]})
    comparisons = {
        name: guard['compare'](list(data.values()), output)
        for name, output in [('locked', predictions), ('unrestricted_diagnostic', unrestricted)]
    }
    report = dict(stamp=stamp, prior_completed_receipt=prior_stamp, gt_used_for_technical_ceiling_only=True, attempted=len(cases),
                  flow_counts={'/'.join(k): v for k, v in sorted(counts.items())},
                  results={name:{'groups':{k:g for k,g in result['groups'].items()
                                          if k in ('research_230','development','validation')},
                                 'technical_gates':result['technical_gates']}
                           for name,result in comparisons.items()},
                  cases=cases)
    scope.save_once(HERE / '上限实测.json', report)
    for name, result in comparisons.items():
        for key in ('research_230', 'development', 'validation'):
            group = result['groups'][key]
            print(name, key, [(group[s]['prefix']['pt']['correct'], group[s]['whole']['correct'])
                              for s in ('baseline','candidate')], flush=True)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'worker':
        with patch.object(worker, 'fixed_case', intervention):
            worker.worker()
    else:
        run()
