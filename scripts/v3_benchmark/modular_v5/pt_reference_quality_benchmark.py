"""Only change the35-field quality head's training parent to the frozen reference."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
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
    dest=out/'PT质量训练参考父窗';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json');assert ctl['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})};trial=study/'V5/连续性核验';refs=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows'];parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    old_models={n:joblib.load(trial/f'父结构独立退离与前置否决/{n}-同窗价带.joblib')[1] for n in models};rows=[]
    for r in refs:
        n=r['n'];p=parents[n];c=next(c for c in cells if c['n']==n and c['dim']=='pt')
        assert by[n]['split']=='development' and p['sha']==c['input_sha'] and r['target']==c['reference']
        ctx=Context.freeze(market[str(n)],p['at'],p['side'],[p['start'],p['end']]);assert digest(ctx.dataset)==p['sha']
        vector=assess(ctx,r['arms']['given_both']['band'],old_models[profiles[str(n)]['profile']]).facts['vector']
        rows.append(dict(n=n,cluster=r['cluster'],y=r['target'],old=r['arms']['given_both']['x'],new=vector,
            reference_parent=list(ctx.parent),reference_band=r['arms']['given_both']['band'],input_sha=p['sha'],annotation_sha=p['annotation_sha']))
    quality={};fit_stats={}
    for name,b in models.items():
        train=[r for r in rows if r['cluster'] in b.pt['train_sources'] and r['y'] in ('A','B')];old=old_models[name];y=[r['y'] for r in train]
        verify_lr(old,clone(old).fit([r['old'] for r in train],y));X=[r['new'] for r in train];head=clone(old).fit(X,y);quality[name]=head
        fit_stats[name]=dict(original35_frozen_LR_reproduced=True,cases=len(train),classes=Counter(y),changed_rows=sum(r['old']!=r['new'] for r in train),
            unchanged_parameters=head.get_params()==old.get_params(),source_clusters=sorted(b.pt['train_sources']))
        joblib.dump(dict(model=head,features=35,train_sources=sorted(b.pt['train_sources']),spec_sha=digest(spec)),dest/f'{name}.joblib');print('fit',name,{k:v for k,v in fit_stats[name].items() if k!='source_clusters'},flush=True)
    save(dest/'training_designs.json',rows);save(dest/'fit_verification.json',fit_stats)
    conditional=Counter();conditional_rows=[]
    for r in rows:
        name=profiles[str(r['n'])]['profile'];assert r['cluster'] not in fit_stats[name]['source_clusters'];old=str(old_models[name].predict([r['new']])[0]);new=str(quality[name].predict([r['new']])[0])
        if r['y'] in ('A','B'):conditional.update(cases=1,old35_correct=old==r['y'],new_correct=new==r['y'],gain=new==r['y']!=old,loss=old==r['y']!=new)
        conditional_rows.append(dict(n=r['n'],old=old,new=new,reference=r['y']))
    save(dest/'known_geometry_component_score.json',dict(stats=conditional,rows=conditional_rows,unsupported_targets=[r['n'] for r in rows if r['y'] not in ('A','B')],scope='Supplied reference parent and band; source-heldout A/B component diagnostic only, not automatic acceptance.'))
    print('conditional',conditional,flush=True)
    points=read(out/'当前逐维上下文/receipts.json');base=read(Path(ctl['predictions']));wide=read(out/'父窗外沿价位种子回退/automatic_predictions.json');wide_points=read(out/'父窗外沿价位种子回退/given_contexts.json');wide_checks={r['n']:r for r in read(out/'父窗外沿价位种子回退/reuse_checks.json')};prior=out/'PT对象内独立质量头'
    completed={}
    for arm,use_wide in [('current_prelaunch',False),('wide_prelaunch',True)]:
        folder=dest/arm;folder.mkdir(exist_ok=True);prior_pred=read(prior/arm/'automatic_predictions.json');reviews={};given=defaultdict(Counter);given_rows=[]
        def get(n,at,side):
            key=f'{n}/{at}_{side}'
            if key not in reviews:
                point=points['records'][key];name=profiles[str(n)]['profile'];b=models[name];ctx=Context.freeze(market[str(n)],at,side)
                assert digest(ctx.dataset)==point['input_sha'] and by[n]['cluster'] not in fit_stats[name]['source_clusters']
                if not use_wide:pre=point['pre_pt']
                elif key in wide_points and wide_points[key]['parent']==point['parent']:pre=point['pre_pt']
                elif key in wide_points and 'pre_pt' in wide_points[key]:pre=wide_points[key]['pre_pt']
                else:
                    with context_scope(b,True):pre=before_pt(ctx,b)['pre_pt']
                with context_scope(b,use_wide):g,trace=review(ctx.dataset,at,side,pre,b.pt,b.stop,quality[name],True)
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
            b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];sources={'historical35_same_context':prior_pred};same_current=not use_wide or not wide_checks[n]['changes']
            if use_wide:sources['wide_seed']=wide
            if same_current:sources.update(accepted=base,**completed)
            match=next((a for a,p in sources.items() if p[key]['grades']==g),None);check=match is not None and not sentinel
            if match is not None and not check:pred[key]={**sources[match][key],'replayed':False,'reused_from':match}
            else:
                result=predict(dict(dataset=market[key],sha256=m['sha']),models[name],quality[name],True,use_wide)
                assert (result['bar'],result['direction'],result['grades'])==(b['bar'],b['direction'],g)
                if check:assert result['research_horizon']==sources[match][key]['group'];sentinel=True
                pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=g,group=result['research_horizon'],replayed=True)
            save(path,pred)
        save(folder/'automatic_predictions.json',pred);save(folder/'context_reviews.json',reviews);completed[arm]=pred
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs);z=score_case(prior_pred[str(n)],cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],prior35_exact=z['exact'],prior35_flat=z['correct'],prior35_group=prior_pred[str(n)]['group']==m['group'],vs_prior_gain=y['exact'] and not z['exact'],vs_prior_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
        save(folder/'automatic_score.json',dict(stats=stats,changes=changes));print(arm,'automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
