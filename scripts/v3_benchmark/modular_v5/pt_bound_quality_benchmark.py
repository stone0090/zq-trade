"""Reuse exact frozen object-conditioned heads; isolate module/cutoff/context."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v4 import load
from .pt_bound_quality import assess
from .bound_quality_runtime import review,predict,context_scope
from .entry_assessment import before_pt
from .pt_context_alignment_benchmark import verify_lr


def run(study,source,out):
    dest=out/'PT对象内独立质量头';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json')
    assert ctl['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})};trial=study/'V5/连续性核验';refs=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows'];parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    quality={};fitted={};producer_rows=[]
    for name,b in models.items():
        path=trial/f'父结构独立退离与前置否决/{name}-同窗价带.joblib';old=joblib.load(path)[1]
        assert set(read(study/f'profiles-visits/{name}.json')['train_clusters'])==set(b.pt['train_sources'])
        train=[r for r in refs if r['cluster'] in b.pt['train_sources'] and r['target'] in ('A','B')]
        X=[r['arms']['given_both']['x'] for r in train];y=[r['target'] for r in train];verify_lr(old,clone(old).fit(X,y))
        quality[name]=old;fitted[name]=dict(exact_frozen35_scaler_and_LR_reproduced=True,cases=len(train),classes=Counter(y),
            file=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train_clusters=sorted(b.pt['train_sources']))
        print('frozen35',name,len(train),flush=True)
    # given_both supplies price center+width, not the parent. Reconstruct the
    # actual historical machine window recorded by that frozen experiment.
    # This is a component-interface audit, never automatic inference input.
    for r in refs:
        n=r['n'];p=parents[n];name=profiles[str(n)]['profile'];assert r['cluster'] not in fitted[name]['train_clusters'] and by[n]['split']=='development'
        window=read(trial/f'修正后配对/predictions/{n:03}.json')['scores'][f"{p['at']}_long"]['a']['window']
        ctx=Context.freeze(market[str(n)],p['at'],p['side'],[window['start'],min(window['end'],p['at']-1)])
        result=assess(ctx,r['arms']['given_both']['band'],quality[name])
        np.testing.assert_allclose(result.facts['vector'],r['arms']['given_both']['x'],rtol=1e-12,atol=1e-12)
        producer_rows.append(dict(n=n,input_sha=digest(ctx.dataset),machine_window=list(ctx.parent),predicted=result.grade,reference=r['target']))
    save(dest/'frozen_model_verification.json',fitted);save(dest/'known_geometry_schema.json',dict(rows=producer_rows,columns=35,
        supported_AB=sum(r['reference'] in ('A','B') for r in producer_rows),AB_correct=sum(r['reference']==r['predicted'] for r in producer_rows if r['reference'] in ('A','B')),
        scope='65 supplied-band/historical-machine-window component diagnostics only. The annotated parent was not used. Not automatic localization or acceptance.'))
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==ctl['variant'];base=read(Path(ctl['predictions']));wide=read(out/'父窗外沿价位种子回退/automatic_predictions.json');wide_points=read(out/'父窗外沿价位种子回退/given_contexts.json');wide_checks={r['n']:r for r in read(out/'父窗外沿价位种子回退/reuse_checks.json')}
    completed={}
    for arm,clip,use_wide in [('current_full',False,False),('current_prelaunch',True,False),('wide_prelaunch',True,True)]:
        folder=dest/arm;folder.mkdir(exist_ok=True);reviews={};given=defaultdict(Counter);given_rows=[]
        def get(n,at,side):
            key=f'{n}/{at}_{side}'
            if key not in reviews:
                point=points['records'][key];name=profiles[str(n)]['profile'];b=models[name];ctx=Context.freeze(market[str(n)],at,side)
                assert digest(ctx.dataset)==point['input_sha'] and by[n]['cluster'] not in fitted[name]['train_clusters']
                if not use_wide:pre=point['pre_pt']
                elif key in wide_points and wide_points[key]['parent']==point['parent']:pre=point['pre_pt']
                elif key in wide_points and 'pre_pt' in wide_points[key]:pre=wide_points[key]['pre_pt']
                else:
                    with context_scope(b,True):pre=before_pt(ctx,b)['pre_pt']
                with context_scope(b,use_wide):g,trace=review(ctx.dataset,at,side,pre,b.pt,b.stop,quality[name],clip)
                reviews[key]=dict(grades=g,trace=plain(trace))
            return reviews[key]
        for c in cells:
            if c['dim']!='pt':continue
            n=c['n'];old=points['records'][f"{n}/{c['at']}_{c['side']}"]['grades']['pt'];new=get(n,c['at'],c['side'])['grades']['pt'];truth=c['reference']
            for scope in ('all',by[n]['split']):given[scope].update(total=1,old_correct=old==truth,new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
            given_rows.append(dict(n=n,old=old,new=new,reference=truth))
        save(folder/'given_pt_score.json',dict(stats=given,rows=given_rows));print(arm,'given',dict(given),flush=True)
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
        for m in meta:
            n=m['n'];key=str(n)
            if key in pred:continue
            b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];same_context=not use_wide or not wide_checks[n]['changes'];sources={}
            if use_wide:sources['wide_seed']=wide
            if same_context:sources.update(accepted=base,**completed)
            match=next((name for name,p in sources.items() if p[key]['grades']==g),None);check=match is not None and not sentinel
            if match is not None and not check:pred[key]={**sources[match][key],'replayed':False,'reused_from':match}
            else:
                result=predict(dict(dataset=market[key],sha256=m['sha']),models[name],quality[name],clip,use_wide)
                assert (result['bar'],result['direction'],result['grades'])==(b['bar'],b['direction'],g)
                if check:assert result['research_horizon']==sources[match][key]['group'];sentinel=True
                pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=g,group=result['research_horizon'],replayed=True)
            save(path,pred)
            if len(pred)%40==0:print(arm,'processed',len(pred),flush=True)
        save(folder/'automatic_predictions.json',pred);save(folder/'context_reviews.json',reviews);completed[arm]=pred
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
        save(folder/'automatic_score.json',dict(stats=stats,changes=changes));print(arm,'automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
