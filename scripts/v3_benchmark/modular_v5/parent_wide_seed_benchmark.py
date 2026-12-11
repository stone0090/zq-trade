"""New context-candidate fallback; frozen models and automatic entry unchanged."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v4 import load
from .parent_pt_reactions import select as accepted_select
from .parent_wide_seed import select
from .wide_seed_runtime import predict,context_scope
from .entry_assessment import before_pt
from .pt_retained_witness import review
from .parent_pairwise import hit
from core import teacher_v3_runtime as runtime


def run(study,source,out):
    dest=out/'父窗外沿价位种子回退';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    cells=read(study/'full-visits-cells.json');models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})}
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant'];base=read(Path(control['predictions']))
    original=runtime.select_structure;cache={};traces={}
    def proposed(n,at,side):
        name=profiles[str(n)]['profile'];ctx=Context.freeze(market[str(n)],at,side);key=name,digest(ctx.dataset),side
        if key not in cache:
            snapshot=dict(dataset=ctx.dataset,sha256=key[1]);raw=original(snapshot,side);old,old_trace=accepted_select(snapshot,side,raw,models[name].pt['selector'])
            new,trace=select(snapshot,side,old,old_trace,models[name].pt['selector']);cache[key]=(old,new);traces['/'.join(key)]=trace
            if new['main']!=old['main']:
                assert new['main'][0]<old['main'][0] and new['main'][1]==old['main'][1] and new.get('rear')==old.get('rear')
        return cache[key]
    coordinates=Counter();coord_rows=[]
    for r in read(study/'V5/连续性核验/开发父窗监督.json'):
        n=r['n'];old,new=proposed(n,r['at'],r['side']);x=bool(old['main'] and hit(old['main'],r));y=bool(new['main'] and hit(new['main'],r))
        coordinates.update(total=1,old=x,new=y,gain=y and not x,loss=x and not y,changed=old['main']!=new['main'])
        coord_rows.append(dict(n=n,old=old['main'],new=new['main'],reference=[r['start'],r['end']],old_hit=x,new_hit=y))
    save(dest/'coordinate_score.json',dict(stats=coordinates,rows=coord_rows,scope='115 supplied-clock development parent diagnostics, not automatic clock accuracy. Canonical miss is not proof all alternative windows are invalid.'))
    print('coordinates',coordinates,flush=True)
    given={};given_changed=[]
    def assess(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in given:
            point=points['records'][key];old,new=proposed(n,at,side)
            assert old['main']==point['parent']
            if old==new:given[key]=dict(grades=point['grades'],parent=new['main'],reused=True)
            else:
                b=models[profiles[str(n)]['profile']];ctx=Context.freeze(market[str(n)],at,side)
                with context_scope(b):
                    before=before_pt(ctx,b);g,trace=review(ctx.dataset,at,side,before['pre_pt'],b.pt,b.stop,enabled=True,band_mode='candidate',close_tolerance=0)
                given[key]=dict(grades=g,parent=new['main'],pre_pt=before['pre_pt'],pt_review=plain(trace),reused=False)
                given_changed.append(dict(n=n,at=at,side=side,old_parent=old['main'],new_parent=new['main'],old=point['grades'],new=g))
        return given[key]
    given_stats=defaultdict(Counter);given_cases=defaultdict(list)
    for c in cells:
        n=c['n'];g=assess(n,c['at'],c['side'])['grades'];old=points['records'][f"{n}/{c['at']}_{c['side']}"]['grades'];x=old[c['dim']]==c['reference'];y=g[c['dim']]==c['reference'];given_cases[n].append((x,y))
        for scope in ('all',by[n]['split'],c['dim']):given_stats[scope].update(cells=1,old_correct=x,new_correct=y,gain=y and not x,loss=x and not y)
    given_case_stats=defaultdict(Counter)
    for n,rr in given_cases.items():
        x=all(r[0] for r in rr);y=all(r[1] for r in rr)
        for scope in ('all',by[n]['split']):given_case_stats[scope].update(cases=1,old_exact=x,new_exact=y,gain=y and not x,loss=x and not y)
    save(dest/'given_score.json',dict(cells=given_stats,cases=given_case_stats,changes=given_changed));print('given',dict(given_case_stats),dict(given_stats)['all'],flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred);reused=[];runtime_calls=[]
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];model=models[profiles[key]['profile']];assert m['cluster'] not in model.pt['train_sources']
        ds=market[key];requests={(b['bar'],b['direction']),(len(ds['bars'])-1,'long'),(len(ds['bars'])-1,'short')};changes=[]
        for at,side in sorted(requests):
            old,new=proposed(n,at,side)
            if old!=new:changes.append(dict(at=at,side=side,old=old['main'],new=new['main']))
        check=not changes and not sentinel
        if changes or check:
            def observe(fr,side,old,new,trace):runtime_calls.append(dict(n=n,input_sha=fr['sha256'],side=side,old=old['main'],new=new['main'],status=trace['status']))
            result=predict(dict(dataset=ds,sha256=m['sha']),model,observe)
            assert (result['bar'],result['direction'])==(b['bar'],b['direction'])
            expected=assess(n,b['bar'],b['direction'])['grades'];assert result['grades']==expected
            if check:assert (result['grades'],result['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        reused.append(dict(n=n,changes=changes,reused=not(changes or check)));save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'reuse_checks.json',reused);save(dest/'runtime_context_calls.json',runtime_calls)
    save(dest/'selection_receipts.json',traces);save(dest/'given_contexts.json',given)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
