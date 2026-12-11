"""Append exactly one spacing-persistence feature to reproduced35-field heads."""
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
from .pt_persistent_quality import features
from .persistent_quality_runtime import review,predict,context_scope
from .entry_assessment import before_pt
from .pt_context_alignment_benchmark import verify_lr


def run(study,source,out):
    dest=out/'PT质量连续时间特征';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json');assert ctl['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})};prior=out/'PT质量训练参考父窗';original={name:joblib.load(prior/f'{name}.joblib') for name in models};rows=read(prior/'training_designs.json');parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};design=[]
    for r in rows:
        n=r['n'];p=parents[n];ctx=Context.freeze(market[str(n)],p['at'],p['side'],r['reference_parent']);assert digest(ctx.dataset)==r['input_sha']
        measured=features(ctx,r['reference_band']);np.testing.assert_allclose(measured.facts['vector'][:35],r['new'],rtol=1e-12,atol=1e-12)
        design.append({**r,'vector':measured.facts['vector'],'spacing':measured.facts['spacing']})
    assert len(design)==65
    controls={};training={}
    for name,b in models.items():
        old=original[name];assert old['spec_sha']==digest(read(prior/'spec.json'));assert set(old['train_sources'])==set(b.pt['train_sources'])
        train=[r for r in design if r['cluster'] in b.pt['train_sources'] and r['y'] in ('A','B')]
        assert all(by[r['n']]['split']=='development' for r in train)
        X=[r['vector'][:35] for r in train];y=[r['y'] for r in train];verify_lr(old['model'],clone(old['model']).fit(X,y));training[name]=train
        controls[name]=dict(exact35_features_rebuilt=True,exact35_scaler_and_LR_reproduced=True,cases=len(train))
    save(dest/'control_reproduction.json',controls);print('controls',controls,flush=True)
    quality={};fits={}
    for name,b in models.items():
        old=original[name]['model'];train=training[name];X=[r['vector'] for r in train];y=[r['y'] for r in train];head=clone(old).fit(X,y)
        for stage in old.named_steps:
            assert type(head.named_steps[stage]) is type(old.named_steps[stage])
            assert head.named_steps[stage].get_params(deep=False)==old.named_steps[stage].get_params(deep=False)
        quality[name]=head;fits[name]=dict(cases=len(train),columns=36,classes=Counter(y),parameter_values_equal=True,
            added_feature='largest_gap_with_three_strong_geometric_groups/window_bars',spacing_coefficient_for_B=float(head[1].coef_[0,-1]))
        joblib.dump(dict(model=head,features=36,train_sources=sorted(b.pt['train_sources']),spec_sha=digest(spec)),dest/f'{name}.joblib');print('fit',name,fits[name],flush=True)
    save(dest/'training_designs.json',design);save(dest/'fit_verification.json',fits)
    component=Counter();component_rows=[]
    for r in design:
        name=profiles[str(r['n'])]['profile'];assert r['cluster'] not in original[name]['train_sources']
        old=str(original[name]['model'].predict([r['vector'][:35]])[0]);new=str(quality[name].predict([r['vector']])[0])
        if r['y'] in ('A','B'):component.update(cases=1,old_correct=old==r['y'],new_correct=new==r['y'],gain=new==r['y']!=old,loss=old==r['y']!=new)
        component_rows.append(dict(n=r['n'],old=old,new=new,reference=r['y'],spacing=r['spacing']))
    assert component['old_correct']==44
    save(dest/'known_geometry_component_score.json',dict(stats=component,rows=component_rows,unsupported=[r['n'] for r in design if r['y'] not in ('A','B')],scope='Only63 supported A/B given-reference-parent+band component examples. Not automatic localization/acceptance.'))
    print('component',component,flush=True)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==ctl['variant'];base=read(Path(ctl['predictions']));wide=read(out/'父窗外沿价位种子回退/automatic_predictions.json');wide_points=read(out/'父窗外沿价位种子回退/given_contexts.json');wide_checks={r['n']:r for r in read(out/'父窗外沿价位种子回退/reuse_checks.json')};completed={}
    for arm,use_wide in [('current_prelaunch',False),('wide_prelaunch',True)]:
        folder=dest/arm;folder.mkdir(exist_ok=True);prior_pred=read(prior/arm/'automatic_predictions.json');historical_pred=read(out/f'PT对象内独立质量头/{arm}/automatic_predictions.json');reviews={};given=defaultdict(Counter);given_rows=[]
        def get(n,at,side):
            key=f'{n}/{at}_{side}'
            if key not in reviews:
                point=points['records'][key];name=profiles[str(n)]['profile'];b=models[name];ctx=Context.freeze(market[str(n)],at,side)
                assert digest(ctx.dataset)==point['input_sha'] and by[n]['cluster'] not in b.pt['train_sources']
                if not use_wide:pre=point['pre_pt']
                elif key in wide_points and wide_points[key]['parent']==point['parent']:pre=point['pre_pt']
                elif key in wide_points and 'pre_pt' in wide_points[key]:pre=wide_points[key]['pre_pt']
                else:
                    with context_scope(b,True):pre=before_pt(ctx,b)['pre_pt']
                with context_scope(b,use_wide):g,trace=review(ctx.dataset,at,side,pre,b.pt,b.stop,quality[name])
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
            b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];sources={'same_context35':prior_pred,'same_context_historical35':historical_pred};same_current=not use_wide or not wide_checks[n]['changes']
            if use_wide:sources['wide_seed']=wide
            if same_current:sources.update(accepted=base,**completed)
            match=next((a for a,p in sources.items() if p[key]['grades']==g),None);check=match is not None and not sentinel
            if match is not None and not check:pred[key]={**sources[match][key],'replayed':False,'reused_from':match}
            else:
                result=predict(dict(dataset=market[key],sha256=m['sha']),models[name],quality[name],use_wide)
                assert (result['bar'],result['direction'],result['grades'])==(b['bar'],b['direction'],g)
                if check:assert result['research_horizon']==sources[match][key]['group'];sentinel=True
                pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=g,group=result['research_horizon'],replayed=True)
            save(path,pred)
        save(folder/'automatic_predictions.json',pred);save(folder/'context_reviews.json',reviews);completed[arm]=pred
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs);z=score_case(prior_pred[str(n)],cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],ref35_exact=z['exact'],ref35_flat=z['correct'],ref35_group=prior_pred[str(n)]['group']==m['group'],vs_ref35_gain=y['exact'] and not z['exact'],vs_ref35_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
        save(folder/'automatic_score.json',dict(stats=stats,changes=changes));print(arm,'automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
