"""Independent DL benchmarks from the same frozen research baseline."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / ('20261201_DL' + name))
                for name in ('双次收线', '同入口窗', '主窗改判溯源', '早期分类输入')]
from 已验研究基线 import CACHE, LOCK, accepted, receipt
from 冻结评测 import expected, points, read
from 主窗分歧逐层取证 import upstream
from scripts.v3_benchmark.modular_v5.contracts import Context, digest

ARCHIVE = ROOT / '20261201_DL同段根数'
WINDOW = ROOT / '20261201_DL同入口窗'
EARLY = ROOT / '20261201_DL早期分类输入'
ENTRY_RECEIPT = HERE / '入口定点复核.json'
WINDOWS = ('selected_structure', 'balance_envelope_32', 'balance_envelope_64', 'balance_envelope_96')
MINIMUM = 90
INTERVENTIONS = {
    'automatic': (False, False),
    'given_direction': (False, True),
    'given_close': (True, False),
    'given_entry': (True, True),
}


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def baseline():
    result = {}
    for name, n in (('development', 188), ('validation', 55)):
        file = receipt(name)
        row = read(file)
        scope = row['score']['all']['after']
        assert row['accepted'] and scope['dl_n'] == scope['n'] == n
        result[name] = dict(metrics=scope, receipt_sha=sha(file))
    return result


@lru_cache(maxsize=1)
def development():
    records, outcomes = accepted('development')
    entries = []
    for row in records:
        p = outcomes[row['id']]['prediction']
        ref = expected(next(c for c in row['reference']['cells'] if c['dim'] == 'dl'))
        entries.append(dict(id=row['id'], chart=row['dataset'], source_sha=row['input_sha'], point=points(p),
                            automatic_grade=p['grades']['dl'], reference=ref))
    assert len(entries) == baseline()['development']['metrics']['dl_n']
    return entries


def compare_entry(row, provide_close=False, provide_direction=False):
    at, side, stamp = row['point']
    target_at, target_side, target_stamp, _ = row['reference']
    new_at = target_at if provide_close else at
    new_side = target_side if provide_direction else side
    if (new_at, new_side) != (at, side):
        stamp = digest(Context.freeze(row['chart'], new_at, new_side).dataset)
    return (new_at, new_side, stamp), (target_at, target_side, target_stamp)


def reachability(row):
    """Use the unchanged candidate menu and independent supplied-coordinate grade."""
    w = upstream.clock.runtime()
    from 未完成外沿试探的研究入口 import grade_at, saved_heads

    chart = row['chart']
    found = {}
    with w.deps.threadpool_limits(limits=1):
        menu = w.ty.engine.menu(chart)
        choices = {tuple(menu['coords'][i][:2]): rank for rank, i in enumerate(menu['order'], 1)}
        outputs = {}
        for mode, args in INTERVENTIONS.items():
            point, _ = compare_entry(row, *args)
            at, side, stamp = point
            if point == row['point']:
                grade = dict(engine_fixed=None, after_original_geometry=None, retained=row['automatic_grade'])
            else:
                if point not in outputs:
                    pred = w.deps.at(w.ty.bank, chart, menu, (at, side))
                    assert points(pred) == point
                    raw = pred['grades']['dl']
                    corrected, _ = grade_at(chart['bars'][:at+1], side, raw, saved_heads())
                    outputs[point] = dict(engine_fixed=raw, after_original_geometry=corrected, retained=None)
                grade = outputs[point]
            found[mode] = dict(point=point, menu_rank=choices.get((at, side)), **grade)
    return dict(id=row['id'], modes=found)


def entry_manifest(rows):
    return dict(baseline_lock_sha=sha(LOCK), baseline_cache_sha=sha(CACHE),
                cases=[dict(id=r['id'], source_sha=r['source_sha'], point=list(r['point']),
                            reference=list(r['reference'])) for r in rows])


def measured_entries(incomplete):
    manifest = entry_manifest(incomplete)
    if ENTRY_RECEIPT.is_file():
        cached = read(ENTRY_RECEIPT)
        assert cached['manifest'] == manifest
        menu = cached['entries']
    else:
        with ProcessPoolExecutor(min(4, max(1, len(incomplete)))) as pool:
            menu = list(pool.map(reachability, incomplete))
        with ENTRY_RECEIPT.open('x') as f:
            json.dump(dict(manifest=manifest, entries=menu), f, ensure_ascii=False, indent=2, allow_nan=False)
    assert [r['id'] for r in menu] == [r['id'] for r in incomplete]
    for row, result in zip(incomplete, menu, strict=True):
        for mode, args in INTERVENTIONS.items():
            assert tuple(result['modes'][mode]['point']) == compare_entry(row, *args)[0]
    return menu


def entry():
    t = baseline()
    rows = development()
    tally = Counter()
    for row in rows:
        for mode, args in INTERVENTIONS.items():
            proposed, ref = compare_entry(row, *args)
            tally[mode] += proposed == ref
        p, ref = row['point'], row['reference'][:3]
        tally['close_only'] += p[0] == ref[0]
        tally['direction_only'] += p[1] == ref[1]
    assert tally['automatic'] == t['development']['metrics']['entry']
    incomplete = [r for r in rows if r['point'] != r['reference'][:3]]
    menu = measured_entries(incomplete)
    check = {r['id']: r for r in incomplete}
    recovered = sum(result['modes']['given_entry']['after_original_geometry']
                    == check[result['id']]['reference'][3] for result in menu)
    validation = t['validation']['metrics']
    return dict(module='entry', training=dict(n=len(rows), matches=dict(tally),
                 first_misses=len(incomplete), supplied_entry_fixed_recoverable=recovered,
                 supplied_entry_diagnostic=menu),
                validation=dict(n=validation['n'], direction=validation['direction'],
                  close_and_prefix=validation['clock'], automatic_entry=validation['entry'],
                  current_strict=validation['dl_hit'],
                  theoretical_max_with_entry_only=validation['dl_hit']+validation['n']-validation['entry']),
                scope='Interventions replace only the named coordinate in the original automatic output. '
                      'They do not rerun direction-conditioned ranking. Changed coordinates use the real '
                      'fixed-entry DL engine plus original geometry, separately from research automatic scoring.')


def count_grade(left, end):
    if not (type(left) is int and type(end) is int and 0 <= left <= end):
        raise ValueError('A valid inclusive closed range is required')
    return 'S' if end - left + 1 >= MINIMUM else 'C'


@lru_cache(maxsize=1)
def window_cases():
    annotated = {r['id']: r for r in read(WINDOW / '同入口窗口覆盖.json')['rows'] if r['role'] == 'development'}
    result = []
    for row in development():
        file = ARCHIVE / 'development-实际结构' / (row['id'] + '.json')
        ref = row['reference']
        saved = read(file)['fixed']
        assert saved['entry_sha'] == ref[2]
        end = saved['end']
        eligible = {key: span[0] for key in WINDOWS if (span := saved['spans'].get(key))
                    and 0 <= span[0] <= end}
        reference = annotated.get(row['id'])
        if reference:
            assert (reference['at'], reference['side'], reference['e'], reference['truth']) == (
                ref[0], ref[1], end, ref[3])
        result.append(dict(id=row['id'], end=end, candidates=eligible,
                           reference_left=reference['human'] if reference else None,
                           reference_grade=ref[3], automatic_aligned=row['point'] == ref[:3],
                           final_grade=row['automatic_grade'], evidence_sha=sha(file)))
    return result


def existing_validation():
    file = WINDOW / '固定验证选窗覆盖聚合.json'
    registered = read(file)
    count = registered['count']
    assert registered['audit_sha'] == sha(WINDOW / '固定验证只报选窗覆盖.py')
    assert read(receipt('validation'))['changes'] == 0
    score = baseline()['validation']['metrics']
    assert score['n'] == registered['n'] == sum(count.values())
    assert score['dl_hit'] == count['严格DL已对']
    assert score['n'] - score['entry'] == count['入口错']
    return dict(n=registered['n'], correct=count['严格DL已对'], entry_miss=count['入口错'],
                main_count_agrees=count['直接按机器主窗数根即可正确'],
                alternative_count_agrees=count['仅替代候选窗有正确档'],
                no_matching_count=count.get('现有窗都无正确档', 0), evidence_sha=sha(file))


def window():
    rows = window_cases()
    t = Counter()
    for row in rows:
        w = row['candidates']
        end = row['end']
        truth = row['reference_grade']
        main = w.get(WINDOWS[0])
        grades = {k: count_grade(i, end) for k, i in w.items()}
        t['grade_reference_n'] += 1
        t['main_measured'] += main is not None
        t['main_count_grade'] += grades.get(WINDOWS[0]) == truth
        t['any_count_grade'] += truth in grades.values()
        left = row['reference_left']
        if left is None:
            continue
        t['explicit_left_n'] += 1
        t['main_exact_left'] += main == left
        t['any_exact_left'] += left in w.values()
        t['main_count_grade_with_explicit_left'] += grades.get(WINDOWS[0]) == truth
        t['any_count_grade_with_explicit_left'] += truth in grades.values()
    v = existing_validation()
    return dict(module='window', training=dict(t), validation=v,
                scope='The fixed entry and the observed pre-release right endpoint are shared. '
                      'Grade coverage and exact-reference-left coverage have different denominators. '
                      'A matching duration grade does not establish the same left boundary.')


def rating():
    rows = window_cases()
    origins = read(EARLY / '早期DL评分路径-all.json')
    aligned = {r['id']: r for r in origins['rows'] if r['role'] == 'development'}
    n = Counter()
    for row in rows:
        if row['reference_left'] is not None:
            n['reference_window_n'] += 1
            grade = count_grade(row['reference_left'], row['end'])
            n['correct_given_reference_window'] += grade == row['reference_grade']
        if row['automatic_aligned']:
            n['automatic_same_entry_n'] += 1
            old = aligned[row['id']]
            assert old['truth'] == row['reference_grade']
            n['early_same_entry_correct'] += old['before_text'] == row['reference_grade']
            n['final_same_entry_correct'] += row['final_grade'] == row['reference_grade']
    assert n['final_same_entry_correct'] == baseline()['development']['metrics']['dl_hit']
    v = existing_validation()
    v.update(grade_miss=v['n']-v['correct']-v['entry_miss'],
             current_strict=v['correct'],
             theoretical_max_with_same_entry_grades_only=v['n']-v['entry_miss'],
             existing_machine_windows_grade_oracle=v['correct']+v['main_count_agrees']+v['alternative_count_agrees'])
    return dict(module='rating', training=dict(n), validation=v, early_receipt_sha=sha(EARLY/'早期DL评分路径-all.json'),
                scope='Supplied-reference-window score checks inclusive duration only. The early and final '
                      'rating scores are measured separately on matching automatic entries. '
                      'Validation uses the registered aggregate, without loading charts or individual references.')


MODES = {'entry': entry, 'window': window, 'rating': rating}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('module', choices=(*MODES, 'all'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    modes = list(MODES) if args.module == 'all' else [args.module]
    report = dict(baseline=baseline(), baseline_lock_sha=sha(LOCK), cache_sha=sha(CACHE),
                  sources=dict(window_reference=sha(WINDOW/'同入口窗口覆盖.json')),
                  reports={name: MODES[name]() for name in modes})
    if args.output:
        with args.output.open('x') as f:
            json.dump(report, f, ensure_ascii=False, allow_nan=False, indent=2)
    for name, result in report['reports'].items():
        training = {k: v for k, v in result['training'].items() if k != 'supplied_entry_diagnostic'}
        print(name, training, result['validation'], flush=True)


if __name__ == '__main__':
    main()
