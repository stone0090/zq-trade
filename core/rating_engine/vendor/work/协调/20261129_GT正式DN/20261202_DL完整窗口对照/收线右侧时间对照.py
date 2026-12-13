"""Keep price history through the candidate, and vary only how much follows it."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from 窗口对照输入 import HERE, ROOT, development, read
from DL模块评测 import upstream
from scripts.v3_benchmark.modular_v5.contracts import Context, digest

LATE = ROOT / '20261201_DL有效收线'
EVENT = ROOT / '20261201_DL整理归属'
FILES = (
    LATE / '末根轻越界裸图输入.json',
    LATE / '末根轻越界原行情冷算.json',
    EVENT / '独立定点完整裸图输入.json',
    EVENT / '独立定点自动验收.json',
    EVENT / '独立定点人工冻结.json',
)


def point(p):
    return p['bar'], p['direction'], p['entry_sha']


def external_snapshots():
    quotes, scores, event_charts, event_replay, event_refs = [
        read(path) for path in FILES
    ]
    old_quotes = {r['input_sha']: r for r in scores['result']}
    for dataset in quotes:
        snap = dataset['prefix']
        ident = snap['sha256']
        answer = old_quotes[ident]
        times, side, grade = answer['reference']
        if len(times) == 1:
            yield ident, '轻越界', snap['dataset'], point(answer['prior']), (times[0] - 1, side, grade)
    for dataset in event_charts:
        snap = dataset['prefix']
        ident = snap['sha256']
        answer = event_refs['reference'][ident]
        times = answer['bars']
        if len(times) == 1:
            yield (ident, '独立事件', snap['dataset'],
                   point(event_replay['results'][ident]['research_replay']),
                   (times[0] - 1, answer['side'], answer['dl']))


def inputs():
    for row in development():
        a, d, _, g = row['reference']
        yield dict(id=row['id'], scope='development', chart=row['chart'],
                   old=row['point'], label=(a, d, g), source=row['source_sha'])
    for ident, scope, chart, old, reference in external_snapshots():
        yield dict(id=ident, scope=scope, chart=chart, old=old, label=reference, source=ident)


def assess(row):
    w = upstream.clock.runtime()
    chart = row['chart']
    last = len(chart['bars']) - 1
    old = tuple(row['old'][:2])
    target = tuple(row['label'][:2])
    assert digest(chart) == row['source']

    @lru_cache(None)
    def ranked(at):
        ds = chart if at == last else Context.freeze(chart, at, 'long').dataset
        result = w.ty.engine.menu(ds)
        assert result['sha'] == digest(ds)
        return {tuple(result['coords'][j][:2]): idx
                for idx, j in enumerate(result['order'], 1)}

    def ranks(entry):
        t, _ = entry
        return [ranked(end).get(entry) for end in (t, min(last,t+1),min(last,t+2),last)]

    with w.deps.threadpool_limits(limits=1):
        incumbent = ranks(old)
        likely = [q for q, rank in ranked(last).items()
                  if rank <= 6 and abs(q[0] - old[0]) <= 45 and q != old]
        choices = [{'point': q, 'ranks': ranks(q)} for q in likely]
        target_rank = incumbent if target == old else ranks(target)
    return {k:v for k,v in row.items() if k != 'chart'} | dict(
        old_rank=incumbent, target_rank=target_rank, choices=choices, last=last)


def summarize(results):
    counts = defaultdict(Counter)
    for row in results:
        stat = counts[row['scope']]
        before = row['old'][:2]
        wanted = row['label'][:2]
        stat['n'] += 1
        stat['base_correct'] += before == wanted
        if before != wanted:
            stat['target_at_own_close'] += row['target_rank'][0] is not None
            stat['target_at_final'] += row['target_rank'][-1] is not None
            stat['target_only_in_short_history'] += (row['target_rank'][0] is not None
                                                    and row['target_rank'][-1] is None)
        for arm in ('first', 'sustained'):
            available = [p['point'] for p in row['choices']
                         if p['ranks'][0] == 1 and (arm == 'first' or all(
                             rank == 1 for rank in p['ranks'][:3]))]
            update = available[0] if len(available) == 1 and row['old_rank'][0] != 1 else before
            stat[arm + '/gain'] += before != wanted == update
            stat[arm + '/loss'] += before == wanted != update
            stat[arm + '/changed'] += update != before
    return counts


def main():
    rows = list(inputs())
    store = HERE / '收线右侧逐例'
    store.mkdir(exist_ok=True)
    todo = [r for r in rows if not (store / (r['id'] + '.json')).is_file()]
    if todo:
        with ProcessPoolExecutor(min(6, len(todo))) as pool:
            jobs = [pool.submit(assess, row) for row in todo]
            for idx, job in enumerate(as_completed(jobs), 1):
                result = job.result()
                with (store / (result['id'] + '.json')).open('x') as file:
                    json.dump(result, file, ensure_ascii=False, allow_nan=False)
                if idx % 40 == 0 or idx == len(todo):
                    print(idx, len(todo), flush=True)
    results = [read(store / (row['id'] + '.json')) for row in rows]
    summary = summarize(results)
    with (HERE / '收线右侧时间对照.json').open('x') as file:
        json.dump(dict(counts=summary, rows=results,
                       hashes={str(p):sha256(p.read_bytes()).hexdigest() for p in (*FILES,Path(__file__))}),
                  file, ensure_ascii=False, allow_nan=False, indent=2)
    print(dict(summary), flush=True)
    for r in results:
        if r['old'][:2] != r['label'][:2]:
            print(r['scope'], r['symbol'] if 'symbol' in r else r['id'][:8],
                  r['old'][:2],r['old_rank'],r['label'][:2],r['target_rank'],flush=True)


if __name__ == '__main__':
    main()
