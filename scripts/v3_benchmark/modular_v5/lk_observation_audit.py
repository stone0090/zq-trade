"""Coverage and frozen-kernel parity, not new LK grading accuracy."""
import argparse
from collections import Counter
from pathlib import Path
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .lk_saved_candidate import load as load_saved,bound_measure
from .lk_observation import measure
from v3_entry_events import measure_entry


def run(study,source,out):
    market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json')
    points=read(out/'当前逐维上下文/receipts.json');control=read(out/'active_research_control.json')
    assert points['recipe']==control['variant']
    _,kernel=load_saved(study,'development');base=read(Path(control['predictions']))
    contexts=[]
    for c in cells:
        if c['dim']=='lk':
            point=points['records'][f"{c['n']}/{c['at']}_{c['side']}"]
            contexts.append(dict(n=c['n'],at=c['at'],side=c['side'],parent=point['parent'],scope='given_lk_clock'))
    for m in read(study/'manifest.json'):
        b=base[str(m['n'])];point=points['records'][f"{m['n']}/{b['bar']}_{b['direction']}"]
        contexts.append(dict(n=m['n'],at=b['bar'],side=b['direction'],parent=point['parent'],scope='current_automatic_clock'))
    for ref in read(study/'V5/连续性核验/开发父窗监督.json'):
        c=next((c for c in cells if c['dim']=='lk' and (c['n'],c['at'],c['side'])==(ref['n'],ref['at'],ref['side'])),None)
        if c and c['input_sha']==ref['sha']:
            contexts.append(dict(n=ref['n'],at=ref['at'],side=ref['side'],parent=[ref['start'],ref['end']],scope='supplied_reference_parent'))
    rows=[];stats={};memo={}
    for c in contexts:
        raw=Context.freeze(market[str(c['n'])],c['at'],c['side'],c['parent'])
        launch=len(raw.dataset['bars'])-int(measure_entry(raw.dataset['bars'],raw.side)['proposal_bars'])
        parent=None if raw.parent is None else [raw.parent[0],min(raw.parent[1],launch-1)]
        if parent and parent[1]<parent[0]:parent=None
        ctx=Context.freeze(raw.dataset,raw.at,raw.side,parent,launch);key=ctx.key
        if key not in memo:
            old=bound_measure(raw,kernel);r=measure(ctx);local=r.facts.get('legacy_local_pullback')
            if old:
                assert local and local['status']=='measured'
                for field in ('span','head','peak','low'):assert old[field]==local[field]
                assert tuple(old['facts'])==tuple(local['facts'])
                np.testing.assert_allclose(list(old['facts'].values()),list(local['facts'].values()),rtol=1e-12,atol=1e-12)
            else:assert not local or local['status']=='missing_evidence'
            memo[key]=dict(result=dict(status=r.status,facts=r.facts,spans=r.spans),old_present=bool(old))
        item=memo[key];stats.setdefault(c['scope'],Counter()).update(contexts=1,distribution_measured=item['result']['status']=='measured',old_local_measured=item['old_present'],old_local_missing=not item['old_present'],parity_checks=1)
        if not item['old_present']:
            reason=item['result']['facts'].get('legacy_local_pullback',{}).get('reason',item['result']['facts'].get('reason'))
            stats[c['scope']][str(reason)]+=1
        rows.append({**c,'input_sha':digest(raw.dataset),'observation_key':key})
    dest=out/'LK观测职责拆分';dest.mkdir(exist_ok=True)
    save(dest/'coverage.json',dict(stats=stats,contexts=rows,observations=memo,unique_contexts=len(memo),
        limitations=['No new classifier, shoulder truth or automatic score; current50/315/128 unchanged.',
        'Audit explicitly supplies the old heuristic launch to reproduce legacy spans; module itself never infers it.',
        'An available temporal distribution is not proof of a valid contour, independent structure or complete right shoulder.']))
    print(dict(stats),'unique',len(memo),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
