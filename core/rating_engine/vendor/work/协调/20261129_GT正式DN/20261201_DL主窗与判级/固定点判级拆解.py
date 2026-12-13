"""Observe the production grading decisions at the same frozen entry."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent/'20261201_DL同入口窗'
sys.path.insert(0,str(PRIOR))
from 同入口窗对照 import BASE, accepted, expected, label, points, read, supplementary
from 研究行情入口 import runtime


def jobs():
    rows, results = accepted('development')
    for row in rows:
        case = row['id']
        p = results[case]['prediction']
        t, side, sha, truth = expected(next(c for c in row['reference']['cells'] if c['dim']=='dl'))
        if points(p)!=(t,side,sha):
            continue
        f = read(BASE/'development-实际结构'/f'{case}.json')['fixed']
        assert f['entry_sha']==sha
        span = f['spans']['selected_structure']
        if span and span[0]<=f['end']:
            measured = label(span[0],f['end'])
            if measured!=p['grades']['dl']:
                yield dict(id=case, market=row['dataset'], entry=(t,side,sha),
                           prior=p['grades']['dl'], truth=truth, measured=measured, role='development')
    charts = {r['id']:r['dataset'] for r in supplementary()}
    for row in read(PRIOR/'实际判级对照.json')['rows']:
        measured=row['selected']
        if row['aligned'] and measured and measured!=row['verdict']:
            yield dict(id=row['id'],market=charts[row['id']],entry=row['expected'],prior=row['verdict'],
                       truth=row['truth'],measured=measured,role='supplementary')


def investigate(row):
    w=runtime()
    import 固定行情入口的六维输出 as stage
    import 同一价位持续试探的历史实价与机选窗对照 as prices
    import 未完成外沿试探的研究入口 as original
    from scripts.v3_benchmark.modular_v5.facts import plain

    t, side, sha = row['entry']
    chart=row['market']
    bars=chart['bars'][:t+1]
    trace = {}

    def quote_book(*args):
        facts=raw_quote(*args)
        trace['historical_quote']=facts
        return facts

    def with_quotes(*args):
        grade=raw_stage(*args)
        trace['with_quotes']=dict(before=args[2],after=grade,band=args[4])
        return grade

    def with_recent_reset(*args):
        grade=raw_reset(*args)
        trace['recent_reset']=dict(before=args[2],after=grade)
        return grade

    def shoulder(*args):
        facts=raw_shoulder(*args)
        trace['boundary_veto']=dict(apply=bool(facts.get('apply')),end=facts['end'])
        return facts

    raw_quote=prices.historical_evidence
    raw_stage=stage.rate_dl_with_quotes
    raw_reset=stage.rate171
    raw_shoulder=stage.market_veto
    with w.deps.threadpool_limits(limits=1), ExitStack() as scope:
        scope.enter_context(patch.object(prices,'historical_evidence',quote_book))
        scope.enter_context(patch.object(stage,'rate_dl_with_quotes',with_quotes))
        scope.enter_context(patch.object(stage,'rate171',with_recent_reset))
        scope.enter_context(patch.object(stage,'market_veto',shoulder))
        prediction=w.deps.at(w.ty.bank,chart,w.ty.engine.menu(chart),(t,side))
        assert points(prediction)==(t,side,sha)
        grade,flags=original.grade_at(bars,side,prediction['grades']['dl'],original.saved_heads())
    assert prediction['grades']['dl']==trace['recent_reset']['after']
    return plain({k:v for k,v in row.items() if k!='market'}|dict(
        symbol=chart['symbol'],exchange=chart['market'],fixed_initial=grade,flags=flags,trace=trace,
    ))


def summarize(rows):
    stats=Counter()
    for r in rows:
        scope=r['role']+'/'+('would-fix' if r['measured']==r['truth'] else 'would-break')
        stats[scope+'/n']+=1
        if r['fixed_initial']!=r['prior']:
            stats[scope+'/differs-from-current']+=1
        a=r['trace']['with_quotes']
        b=r['trace']['recent_reset']
        for name,match in (
                ('window-supported-before-quote', a['before']==r['measured']),
                ('quote-switch',a['before']!=a['after']),
                ('recent-reset-switch',b['before']!=b['after']),
                ('original-geometry-switch',r['fixed_initial']!=b['after']),
                ('boundary-veto',r['trace']['boundary_veto']['apply'])):
            if match:
                stats[scope+'/'+name]+=1
    return dict(stats)


def main():
    directory=HERE/'冻结点判级回执'
    directory.mkdir(exist_ok=True)
    rows=list(jobs())
    remaining=[r for r in rows if not (directory/f"{r['id']}.json").is_file()]
    with ProcessPoolExecutor(min(6,max(1,len(remaining)))) as pool:
        pending=[pool.submit(investigate,row) for row in remaining]
        for future in as_completed(pending):
            r=future.result()
            with (directory/f"{r['id']}.json").open('x') as f:
                json.dump(r,f,ensure_ascii=False,allow_nan=False,indent=2)
    out=[read(directory/f"{r['id']}.json") for r in rows]
    stats=summarize(out)
    with (HERE/'固定点判级冲突汇总.json').open('x') as f:
        json.dump(stats,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(stats,flush=True)


if __name__=='__main__':
    main()
