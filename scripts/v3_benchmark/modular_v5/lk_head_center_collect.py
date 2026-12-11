"""Prepare one factual scalar on frozen training/runtime LK observations."""
import argparse
from pathlib import Path
from dataclasses import asdict
from collections import Counter
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span_benchmark import verify_sources
from .lk_head_center_shift import measure


def run(study,source,out):
    dest=out/'LK头前后中心单事实';spec=read(dest/'spec.json');verify_sources(spec)
    market=read(source/'读图行情.json');ctl=read(out/'active_research_control.json');points=read(Path(ctl['context_receipts']))['records'];design=read(out/'LK独立C训练父窗对齐/training_designs.json');training={};runtime={};checks=Counter()
    def collect(n,at,side,sha,obs):
        ctx=Context.freeze(market[str(n)],at,side);assert digest(ctx.dataset)==sha;r=measure(ctx,obs)
        if r.status=='measured':
            checks['old_post_head_value_and_window_exact']+=1
            for a,b,other_side in [(7.,100.,side),(-1.,2*max(x['High'] for x in ctx.dataset['bars'])+10.,'short' if side=='long' else 'long')]:
                ds={**ctx.dataset,'bars':[]}
                for bar in ctx.dataset['bars']:
                    o,h,l,c=[bar[k] for k in ('Open','High','Low','Close')]
                    ds['bars'].append({**bar,'Open':a*o+b,'Close':a*c+b,'High':max(a*h+b,a*l+b),'Low':min(a*h+b,a*l+b)})
                other=Context.freeze(ds,at,other_side);actual=measure(other,obs)
                assert abs(actual.facts['value']-r.facts['value'])<1e-9;checks['affine_or_mirror_scalar_exact1e9']+=1
        return asdict(r)
    for name,cohorts in design.items():
        training[name]=[dict(n=r['n'],at=r['at'],side=r['side'],input_sha=r['input_sha'],cluster=r['cluster'],target_C=r['target_C'],reference_lk=r['reference_lk'],selector_path=r['selector_path'],result=collect(r['n'],r['at'],r['side'],r['input_sha'],r['market_observation'])) for r in cohorts['all_market']]
    save(dest/'training_observations.json',training)
    for key,p in points.items():runtime[key]=collect(int(key.split('/')[0]),p['at'],p['side'],p['input_sha'],p['lk_AB15_observation'])
    save(dest/'runtime_observations.json',runtime);save(dest/'collection_checks.json',dict(stats=checks,training_rows={n:len(rs) for n,rs in training.items()},runtime_status=Counter(r['status'] for r in runtime.values()),scope='Training observations repeated across5 source-disjoint folds and runtime241; not601 independent GT items. No head fitted or grade changed.'))
    verify_sources(spec);print(dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
