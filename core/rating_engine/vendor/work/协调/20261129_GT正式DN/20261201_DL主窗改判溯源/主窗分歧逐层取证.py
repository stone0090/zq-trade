"""Trace the chosen coordinate through existing DL safeguards without changing predictions."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import json
import sys

HERE = Path(__file__).resolve().parent
for stage in ('窗口真实分歧', '同入口窗', '双次收线'):
    sys.path.insert(0, str(HERE.parent / ('20261201_DL' + stage)))
from 分歧窗换区候选 import BASE, accepted, upstream, earlier
from 同入口窗对照 import supplementary
from v3_entry_events import measure_entry

ROSTER = HERE / '主窗分歧技术预登记.json'


def read(path):
    return json.loads(path.read_text())


def input_rows():
    registration = read(ROSTER)
    picked = {r['id']: r for r in registration['training']}
    train, current = accepted('development')
    for record in train:
        ident = record['id']
        if ident in picked:
            yield picked[ident] | dict(role='training', chart=record['dataset'],
                                      saved=current[ident]['prediction'])
    earlier_rows = {r['id']: r for r in supplementary()}
    for ident in registration['archived_supplement_to_refresh']:
        row = earlier_rows[ident]
        yield dict(id=ident, role='supplement', chart=row['dataset'],
                   reference=row['truth'], point=(row['at'], row['side'], ident))


def trace(row):
    chart = row['chart']
    if row['role'] == 'supplement':
        initial = upstream.check(chart, False)['after']
        change = earlier(chart, initial)
        live = (change['output'] if change else initial)['prediction']
    else:
        live = row['saved']

    point = tuple(row['point'])
    common = {key: row[key] for key in ('id', 'role', 'reference')}
    common.update(symbol=chart['symbol'], point=point,
                  auto=(*BASE.points(live), live['grades']['dl']))
    if BASE.points(live) != point:
        return common | dict(status='different_entry')

    w = upstream.clock.runtime()
    from 未完成外沿试探的研究入口 import fixed
    from scripts.v3_benchmark.modular_v5.facts import plain

    at, side, stamp = point
    base = w.ty.bank.engine
    route = []
    facts = {}
    disables = set()

    def capture(name, obj, method=None):
        attr = method or name
        raw = getattr(obj, attr)

        def observe(*args, **kwargs):
            result = raw(*args, **kwargs)
            if name in ('quotes', 'boundary'):
                route.append(dict(step=name, before=args[2], after=result))
            elif name == 'natural':
                if result['entry_sha'] == stamp:
                    route.append(dict(step=name, after=result['grades']['dl']))
            elif name == 'joint':
                route.append(dict(step=name, before=args[0]['dl'], after=result['dl']))
            elif name == 'trip':
                facts.setdefault(name, result)
            elif name == 'alternate':
                facts[name] = result
                if result['apply']:
                    disables.add('alternate')
            elif name == 'short_body':
                facts[name] = result
                if result.get('body', {}).get('apart'):
                    disables.add('short_body')
            elif name == 'early_reentry':
                facts[name] = bool(result)
            return result

        return patch.object(obj, attr, observe)

    with w.deps.threadpool_limits(limits=1):
        ctx, spans, counts, _ = base.observations(chart, at, side)
        assert w.deps.digest(ctx.dataset) == stamp
        end = at - int(measure_entry(ctx.dataset['bars'], side)['proposal_bars'])
        span = spans['selected_structure']
        first = span[0]
        main = 'S' if end-first+1 >= 90 else 'C'
        if row['role'] == 'training':
            assert (main,first,end) == tuple(row[k] for k in ('main','first','end'))
        menu = w.ty.engine.menu(chart)

        def fixed_grade():
            p = w.deps.at(w.ty.bank, chart, menu, (at, side))
            assert BASE.points(p) == point
            return p['grades']['dl']

        with ExitStack() as stack:
            for scope in (('alternate', fixed, 'market_veto'), ('trip', fixed.trip_module, 'assess'),
                          ('early_reentry', fixed, 'early_witness'), ('natural', base, 'natural'),
                          ('joint', fixed.joint, 'gated'), ('short_body', fixed, 'check'),
                          ('quotes', fixed, 'rate_dl_with_quotes'), ('boundary', fixed, 'rate171')):
                stack.enter_context(capture(*scope))
            fitted = fixed_grade()

        tests = {}
        if fitted != main:
            for event in route:
                if event.get('after') == event.get('before'):
                    continue
                if event['step'] in ('quotes','boundary'):
                    disables.add(event['step'])
            if facts.get('trip', {}).get('veto'):
                disables.add('trip')
            for gate in sorted(disables):
                if gate == 'quotes':
                    scope = patch.object(fixed,'rate_dl_with_quotes',lambda _a,_b,grade,*rest: grade)
                elif gate == 'boundary':
                    scope = patch.object(fixed,'rate171',lambda _a,_b,grade: grade)
                elif gate == 'short_body':
                    scope = patch.object(fixed,'check',return_value={'body': {'apart':False}})
                elif gate == 'trip':
                    original = fixed.trip_module.assess
                    scope = patch.object(fixed.trip_module,'assess',
                                         lambda *a,**b: dict(original(*a,**b),veto=False))
                else:
                    original = fixed.market_veto
                    scope = patch.object(fixed,'market_veto',
                                         lambda *a,**b: dict(original(*a,**b),apply=False))
                with scope:
                    tests[gate] = fixed_grade()
    return plain(common | dict(status='traced', main=main, first=first, end=end,
                               counts=counts, fixed=fitted, route=route,
                               facts=facts, without=tests))


def main():
    rows = list(input_rows())
    assert len(rows) == 67
    all_results = []
    counts = Counter()
    for role in ('training', 'supplement'):
        batch = [r for r in rows if r['role'] == role]
        # Supplement cold runs load their sealed upstream resources before
        # each worker installs (and retains) the production audit hook.
        recycle = None if role == 'training' else 1
        with ProcessPoolExecutor(6, max_tasks_per_child=recycle) as pool:
            all_results.extend(pool.map(trace, batch))
        print(role, len(batch), 'traced', flush=True)
    for r in all_results:
        role = r['role']
        counts[role+'/'+r['status']] += 1
        if r['status'] != 'traced':
            continue
        main, auto, fixed, truth = r['main'], r['auto'][-1], r['fixed'], r['reference']
        if main == auto:
            counts[role+'/main_agrees_now'] += 1
            continue
        kind = 'can_fix' if main == truth else 'protect'
        counts[f'{role}/{kind}/{auto}→{main}'] += 1
        counts[f'{role}/{kind}/fixed_matches_auto'] += fixed == auto
        if fixed != auto:
            continue
        for gate, grade in r['without'].items():
            if grade == main:
                counts[f'{role}/{kind}/{auto}→{main}/without-{gate}'] += 1
        natural = next(v['after'] for v in r['route'] if v['step'] == 'natural')
        counts[f'{role}/{kind}/{auto}→{main}/natural-{natural}'] += 1
    receipt = dict(counts=dict(counts),rows=all_results,
                   roster_sha=sha256(ROSTER.read_bytes()).hexdigest(),
                   code_sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/'主窗分歧逐层证据.json').open('x') as f:
        json.dump(receipt, f, indent=2, ensure_ascii=False, allow_nan=False)
    print(dict(counts), flush=True)


if __name__ == '__main__':
    main()
