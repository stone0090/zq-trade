"""Supplied-parent diagnostic for the already frozen nine pool misses.

Only the parent range differs. This is not a market parent producer and cannot
be installed in autonomous inference. It neither fits nor returns a PT grade.
"""
import argparse
from collections import Counter
from pathlib import Path
import numpy as np
from .audit import read,save
from .contracts import Context
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .pt_reaction_numeric import candidate_scope
from .pt_reaction_candidates import prepare


def run(study,source,out):
    dest=out/'PT当前价格对象分解审计';spec=read(dest/'parent_diagnostic_spec.json');verify_sources(spec)
    audit=read(dest/'reference65_score.json');market=read(source/'读图行情.json')
    parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')}
    profiles=read(study/'learned-events.json');rows=[];stats=Counter()
    bundles={}
    for r in audit['rows']:
        if r['category']!='absent_from_pool':continue
        n=r['n'];p=parents[n];profile=profiles[str(n)]['profile']
        if profile not in bundles:bundles[profile]=load(study,profile)
        b4=clock_layers(bundles[profile].previous.previous)[-1]
        assert r['source_cluster'] not in b4.pt['train_sources']
        ctx=Context.freeze(market[str(n)],p['at'],'long')
        parent=[p['start'],p['end']]
        with candidate_scope():pair=prepare(ctx.dataset,f"{p['at']}_long",parent=parent,wick=True)
        options,unit=pair;costs=b4.pt['selector'].predict([o['x'] for o in options]);winner=int(np.argsort(costs)[0])
        covered=[i for i,v in enumerate(options) if r['band'][0]<=v['center']<=r['band'][1]]
        row=dict(n=n,key=r['key'],band=r['band'],market_parent=r['parent'],
            supplied_reference_parent=parent,market_coverage=False,
            supplied_parent_pool_covered=bool(covered),
            supplied_parent_selected_inside=winner in covered,
            selected_center=float(options[winner]['center']),
            candidates=[dict(center=float(v['center']),coords=v['coords'],selection_cost=float(costs[i])) for i,v in enumerate(options)],
            matching_candidate_indices=covered,unit=float(unit))
        rows.append(row);stats.update(cases=1,supplied_parent_pool_covered=bool(covered),supplied_parent_selected_inside=winner in covered)
    assert len(rows)==9
    save(dest/'parent_diagnostic.json',dict(stats=stats,rows=rows,
        scope='Only nine already identified development pool misses, same current numeric pool and heldout selector; replace only machine parent with frozen supplied parent. Diagnostic, not autonomous coverage or full-case improvement.'))
    verify_sources(spec);print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
