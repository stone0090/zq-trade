"""Collect one new scalar on completed source-nested/current LK observations."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from .audit import read, save
from .contracts import Context, digest
from .parent_count_fit import sha
from .lk_partial import FEATURES as ORIGINAL
from .lk_trough_order import measure

DEST = 'LK既有谷点顺序单因素'


def run(study, source, out):
    dest=out/DEST; spec=read(dest/'collection_spec.json'); spec_sha=digest(spec)

    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p

    verify()
    market=read(source/'读图行情.json'); meta=read(study/'manifest.json')
    ctl=read(out/'active_research_control.json')
    points=read(Path(ctl['context_receipts']))['records']
    design=read(out/'LK当前市场AB部分观测对照/training_designs.json')['partial15']
    memo={}; parity=0

    def collect(n,at,side,input_sha,observation):
        nonlocal parity
        key=(input_sha,side,digest(observation))
        if key not in memo:
            ctx=Context.freeze(market[str(n)],at,side)
            assert digest(ctx.dataset)==input_sha
            result=measure(ctx,observation)
            if observation is not None:
                augmented=result.facts['observation']
                assert {k:augmented['facts'][k] for k in ORIGINAL}==observation['facts']
                parity+=1
            memo[key]=asdict(result)
        return memo[key]

    training={}; runtime={}
    for name,rows in design.items():
        training[name]=[dict(n=r['n'],at=r['at'],side=r['side'],input_sha=r['input_sha'],
            cluster=r['cluster'],selector_path=r['selector_path'],
            result=collect(r['n'],r['at'],r['side'],r['input_sha'],r['market_observation'])) for r in rows]
    for key,p in points.items():
        runtime[key]=collect(int(key.split('/')[0]),p['at'],p['side'],p['input_sha'],p['lk_AB15_observation'])
    save(dest/'training_observations.json',training)
    save(dest/'runtime_observations.json',runtime)
    counts=Counter(r['status'] for r in runtime.values())
    save(dest/'market_facts_sealed.json',dict(spec_sha=spec_sha,runtime_contexts=len(runtime),
        runtime_status=counts,source_nested_training_rows={n:len(r) for n,r in training.items()},
        unique_market_measurements=len(memo),original15_numerical_parity=parity,
        old_heads_replayed=0,old_selectors_replayed=0,new_models=0,new_automatic_predictions=0,
        scope='New order scalar and numerical15-fact parity only; no classifier/selector/full-path replay.'))
    # References are used for the separate diagnostic summary only after seal.
    cells=read(study/'full-visits-cells.json'); coverage=defaultdict(Counter); details=[]
    by={m['n']:m for m in meta}
    for c in cells:
        if c['dim']!='lk':continue
        key=f"{c['n']}/{c['at']}_{c['side']}";r=runtime[key]
        measured=r['status']=='measured'
        for scope in ('all',by[c['n']]['split'],c['reference']):
            coverage[scope].update(cases=1,measured=measured)
        details.append(dict(n=c['n'],split=by[c['n']]['split'],reference=c['reference'],
            current_grade=points[key]['grades']['lk'],new_value=r['facts']['value'],
            troughs=r['facts'].get('troughs'),reason=r['facts'].get('reason')))
    verify()
    save(dest/'reference_feature_coverage.json',dict(coverage=coverage,details=details,
        scope='Scorer-only LK128 coverage, not accuracy or shoulder truth. All50validation exposed.'))
    save(dest/'collection_complete.json',dict(spec_sha=spec_sha,all_dependencies_exact=True,
        runtime_contexts=len(runtime),unique_market_measurements=len(memo),
        original15_parity=parity,new_models=0,new_automatic_predictions=0))
    print('trough order collected',dict(counts),'unique',len(memo),'coverage',dict(coverage),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','out'):parser.add_argument('--'+arg,type=Path,required=True)
    run(**vars(parser.parse_args()))
