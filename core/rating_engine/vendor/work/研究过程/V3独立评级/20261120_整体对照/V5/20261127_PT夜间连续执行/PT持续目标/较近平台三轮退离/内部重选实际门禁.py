"""Look for the established inner PT level before rating its three independent retreats."""
from collections import Counter
from pathlib import Path
from statistics import median
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
SOURCE = TARGET / '外沿收线确认/研究库候选入口.py'
MARKET = TARGET / '早段端点归属/早窗取证.py'
RETREAT = TARGET / 'S档强反应/退回整理核心/开发核验.py'
ENGINE = TARGET / '真实门禁上限/运行.py'
state, chart, core = (runpy.run_path(str(p)) for p in (SOURCE, MARKET, RETREAT))
scope, guard, BASE = (state[k] for k in ('scope', 'guard', 'BASE'))


def evidence(data, p, reading):
    at, side, fingerprint = guard['point'](p)
    a, z = reading['prelaunch']
    launch = reading['launch']
    context = chart['Context'].freeze(data, at, side)
    assert chart['digest'](context.dataset) == fingerprint
    bars = chart['normalize'](context.dataset['bars'], side)
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * x for x in reading['band'])
    terminal = bars[-1]
    if not terminal['Open'] <= lo <= hi < terminal['Close']:
        return None
    unit = median(q['High'] - q['Low'] for q in bars[max(a, z - 63):z + 1])
    if unit <= 0:
        return None
    old = chart['NOW'](chart['measure'](bars[a:z + 1], (lo, hi), unit))
    if len(old) != 2:
        return None
    peaks = {a + e['peak'] for e in old}
    closest = max((t['High'] for t in bars[launch:at]), default=terminal['Open'])
    center = median((q['Open'] + q['Close']) / 2 for q in bars[a:z + 1])
    lower = max(closest, center, terminal['Open'])
    values = {q['High'] for q in bars[a:z + 1] if lower < q['High'] < lo}
    seen = []
    for quote in sorted(values, reverse=True):
        datum = sign * quote
        checks = core['study'](data, p, {**reading, 'band': [datum, datum]}) or []
        for proof in checks:
            at_inner = [k for k in proof['points'] if bars[k]['High'] < lo]
            at_old = [k for k in proof['points'] if k in peaks]
            if not (len(at_inner) == 2 and len(at_old) == 1
                    and all(proof['full_bodies_beyond_core'])
                    and at in proof['cross'] and proof['terminal_holds']
                    and terminal['Close'] > max(sign * x for x in proof['peak_prices'])):
                continue
            seen.append(dict(line=proof, inner_confirmations=at_inner, shared_original_peak=at_old[0]))
        if seen:
            break
    if not seen:
        return None
    best = max(seen, key=lambda r: min(r['line']['strengths']))
    return dict(window=[a, z], native_band=reading['band'], original_two=sorted(peaks),
                selected=best, same_candle_cleared_both=at, terminal=sign * terminal['Close'])


def inspect_cached(path, p, market, history):
    if not path.is_file():
        return None
    receipt = scope.read(path)
    if (receipt['stamp'] in (history['stamp'], history['prior_completed_receipt'])
        and receipt['market_sha'] == market and receipt['control'] == p and receipt['target'] == 'S'
        and all(receipt['checks'].values())):
        return {k: receipt[k] for k in ('prediction', 'control', 'checks', 'unrestricted_result', 'trace')}
    return None


def run(role):
    assert role in ('development', 'validation')
    archive = ENGINE.parent / '上限实测.json'
    history = scope.read(archive)
    assert history['gt_used_for_technical_ceiling_only'] and history['stamp']['scope'] == scope.sha(scope.ACTIVE)
    lock = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
                sources={str(p): scope.sha(p) for p in (Path(__file__), SOURCE, MARKET, RETREAT, BASE, ENGINE, archive)})
    pin = HERE / '内位三轮退离封存.json'
    if role == 'development':
        scope.save_once(pin, lock)
    else:
        assert scope.read(pin) == lock and scope.read(HERE / 'development较近平台整链.json')['passes']

    dest = HERE / '逐例回执' / role
    dest.mkdir(exist_ok=True, parents=True)
    baseline, truths, candidates, completed, queue = {}, {}, {}, {}, []
    count = Counter()
    for row, p, reading in state['rows'](role):
        i, data = row['id'], row['dataset']
        baseline[i], truths[i] = p, row['reference']
        if p['grades']['pt'] != 'A' or p['grades']['dl'] != 'S' or not reading:
            continue
        fact = evidence(data, p, reading)
        if not fact:
            continue
        tag = scope.scope.digest(data)
        candidates[i] = dict(symbol=data['symbol'], evidence=fact, market=tag)
        old = ENGINE.parent / '逐例回执' / (i + '.json')
        found = inspect_cached(old, p, tag, history)
        path = dest / (i + '.json')
        record = dict(seal=lock, evidence=fact, market=tag)
        if found:
            scope.save_once(path, dict(record, result=found, reused=scope.sha(old)))
            completed[i] = found
            count['reused'] += 1
        else:
            queue.append((i, path, record, dict(market=data, baseline=dict(previous=p, grade='S'))))

    if queue:
        with subprocess.Popen([sys.executable, '-I', '-B', str(ENGINE), 'worker'],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            for i, path, record, request in queue:
                child.stdin.write(json.dumps(request, allow_nan=False) + '\n')
                child.stdin.flush()
                value = child.stdout.readline()
                if not value:
                    raise RuntimeError('Missing isolated rating for ' + i)
                result = json.loads(value)
                scope.save_once(path, dict(record, result=result))
                completed[i] = result
                count['executed'] += 1
            child.stdin.close()
            if child.wait(timeout=25) != 0:
                raise RuntimeError('Isolated rating failed')

    after = {}
    for i, trace in completed.items():
        before, revised = baseline[i], trace['prediction']
        assert guard['point'](before) == guard['point'](revised)
        assert all(before['grades'][k] == revised['grades'][k] for k in ('dl', 'lk'))
        if revised != before:
            assert revised['grades']['pt'] == 'S' and all(trace['checks'].values())
            after[i] = revised
    a, b = (guard['score'](x, truths) for x in (baseline, {**baseline, **after}))
    no_loss = all(not guard['record'](truths[i], baseline[i])['prefix'].get('pt')
                  or guard['record'](truths[i], p)['prefix'].get('pt') for i, p in after.items())
    assert a == scope.read(BASE)['role_scores'][role]['candidate']
    passes = no_loss and b['whole']['correct'] >= a['whole']['correct']
    scope.save_once(HERE / (role + '较近平台整链.json'), dict(role=role, seal=lock, candidates=candidates,
        baseline=a, candidate=b, changed=after, passes=passes, count=dict(count),
        proof_files={i: scope.sha(dest / (i + '.json')) for i in completed}))
    print(role, [r['symbol'] for r in candidates.values()], dict(count),
          [(q['prefix']['pt']['correct'], q['whole']['correct']) for q in (a, b)], passes, flush=True)


if __name__ == '__main__':
    run(sys.argv[1])

