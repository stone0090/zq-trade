"""Shared scorer for a PT-selector-only trial on the frozen V4 context."""
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v3 import context_scope
from .pt_pool import prepare_expanded
from .pt_retained_witness import review
from .pt_selector_trial import predict
from .pt_selector_pool_benchmark import object_result


def evaluate(study,source,out,dest,models,heads,records):
    control=read(out/'active_research_control.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant']
    parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')}
    object_stats=defaultdict(Counter);object_rows=[]
    for r in records:
        n=r['n'];p=parents[n];name=profiles[str(n)]['profile'];b=models[name]
        assert r['cluster'] not in b.pt['train_sources']
        point=points['records'][f"{n}/{p['at']}_long"];ctx=Context.freeze(market[str(n)],p['at'],'long');assert digest(ctx.dataset)==p['sha']==point['input_sha']
        row=dict(n=n,input_sha=point['input_sha'],reference_band=r['truth'],arms={})
        for arm,parent in [('current_machine_parent',point['parent']),('supplied_reference_parent',[p['start'],p['end']])]:
            pair=prepare_expanded(ctx.dataset,f"{p['at']}_long",parent=parent,wick=True);highs={v['High'] for v in ctx.dataset['bars']}
            old=object_result(pair,b.pt['selector'],r['truth'],highs);new=object_result(pair,heads[name],r['truth'],highs)
            row['arms'][arm]=dict(parent=parent,old=old,new=new)
            object_stats[arm].update(total=1,old_strict=old['strict_center_membership'],new_strict=new['strict_center_membership'],gain=new['strict_center_membership'] and not old['strict_center_membership'],loss=old['strict_center_membership'] and not new['strict_center_membership'],old_distance=old['interval_distance_over_unit'],new_distance=new['interval_distance_over_unit'])
        object_rows.append(row)
    save(dest/'object_score.json',dict(stats=object_stats,rows=object_rows,limits='65 development price references, source-heldout. Supplied-parent results are diagnostic; strict interval membership does not certify correct object, width or episodes.'))
    print('objects',dict(object_stats),flush=True)
    reviewed={};given_stats=defaultdict(Counter);given_rows=[]
    def get(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in reviewed:
            point=points['records'][key];name=profiles[str(n)]['profile'];b=models[name];ctx=Context.freeze(market[str(n)],at,side)
            assert digest(ctx.dataset)==point['input_sha'] and by[n]['cluster'] not in b.pt['train_sources']
            with context_scope(b):g,trace=review(ctx.dataset,at,side,point['pre_pt'],{**b.pt,'selector':heads[name]},b.stop,enabled=True,band_mode='candidate',close_tolerance=0)
            reviewed[key]=dict(grades=g,trace=plain(trace))
        return reviewed[key]
    for c in cells:
        if c['dim']!='pt':continue
        n=c['n'];old=points['records'][f"{n}/{c['at']}_{c['side']}"]['grades']['pt'];new=get(n,c['at'],c['side'])['grades']['pt'];truth=c['reference']
        for scope in ('all',by[n]['split']):given_stats[scope].update(total=1,old_correct=old==truth,new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
        given_rows.append(dict(n=n,old=old,new=new,reference=truth))
    save(dest/'given_pt_score.json',dict(stats=given_stats,rows=given_rows));print('given',dict(given_stats),flush=True)
    base=read(Path(control['predictions']));path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];changed=g!=b['grades'];check=not changed and not sentinel
        if changed or check:
            result=predict(dict(dataset=market[key],sha256=m['sha']),models[name],heads[name])
            assert (result['bar'],result['direction'],result['grades'])==(b['bar'],b['direction'],g)
            if check:assert result['research_horizon']==b['group'];sentinel=True
            pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=g,group=result['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        save(path,pred)
        if len(pred)%40==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'context_reviews.json',reviewed)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)
