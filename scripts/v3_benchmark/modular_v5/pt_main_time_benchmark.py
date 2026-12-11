"""Append only time persistence to the source-nested accepted PT design."""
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
from .pt_grade import KEEP
from .pt_pool import auto_band
from .pt_persistent_quality import features
from .pt_main_time_runtime import review,predict,context_scope
from .entry_assessment import before_pt
from .pt_context_alignment_benchmark import verify_lr


def run(study,source,out):
    dest=out/'PT主对照增加时间特征';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json');assert ctl['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})}
    matrices=read(out/'PT训练输入生产者2x2/training_designs.json');cached=read(out/'PT评级去直接启动特征/training_designs.json');receipts=read(out/'PT训练输入生产者2x2/nested_selector_receipts.json');assert len(receipts)==60
    for r in receipts:
        assert r['blocked'] not in r['train_clusters'];assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256']
    design={};controls={}
    for name,b in models.items():
        rows=matrices[name]['legacy_legacy'];assert len(rows)==len(cached[name]);new_rows=[]
        for r,c in zip(rows,cached[name]):
            assert (r['n'],r['key'],r['y'],r['vector'])==(c['n'],c['key'],c['y'],c['vector']);assert by[r['n']]['split']=='development' and by[r['n']]['cluster'] in b.pt['train_sources']
            at,side=r['key'].split('_');window=r['spans']['price_evidence_window'];ctx=Context.freeze(market[str(r['n'])],int(at),side,window);assert digest(ctx.dataset)==r['input_sha'];bars=ctx.dataset['bars'][window[0]:window[1]+1]
            prior=auto_band(bars);half=(prior[1]-prior[0])/2;band=[r['selected_center']-half,r['selected_center']+half];measured=features(ctx,band)
            np.testing.assert_allclose(measured.facts['vector'][:35],r['vector'][:35],rtol=1e-12,atol=1e-12)
            new_rows.append({**r,'spacing':measured.facts['spacing'],'band':band,'vector62':[r['vector'][j] for j in KEEP]+[measured.facts['spacing']['value']]})
        X=np.asarray([r['vector'] for r in rows])[:,KEEP];y=[r['y'] for r in rows];old=b.pt['grader'].model;verify_lr(old,clone(old).fit(X,y));design[name]=new_rows;controls[name]=dict(cases=len(rows),original61_scaler_and_LR_exact=True,all_original66_rows_exact=True,same_object35_reproduced=True)
    save(dest/'control_reproduction.json',controls);save(dest/'training_designs.json',design);print('controls',controls,flush=True)
    heads={};fits={}
    for name,b in models.items():
        old=b.pt['grader'].model;rr=design[name];X=[r['vector62'] for r in rr];y=[r['y'] for r in rr];head=clone(old).fit(X,y)
        for stage in old.named_steps:
            assert type(head.named_steps[stage]) is type(old.named_steps[stage]);assert head.named_steps[stage].get_params(deep=False)==old.named_steps[stage].get_params(deep=False)
        heads[name]=head;fits[name]=dict(cases=len(rr),classes=Counter(y),columns=62,parameter_values_equal=True,spacing_coefficient_for_B=float(head[1].coef_[0,-1]))
        joblib.dump(dict(model=head,train_sources=sorted(b.pt['train_sources']),spec_sha=digest(spec),columns=[*KEEP,'time_persistence']),dest/f'{name}.joblib');print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits)
    points=read(out/'当前逐维上下文/receipts.json');base=read(Path(ctl['predictions']));wide=read(out/'父窗外沿价位种子回退/automatic_predictions.json');wide_points=read(out/'父窗外沿价位种子回退/given_contexts.json');wide_checks={r['n']:r for r in read(out/'父窗外沿价位种子回退/reuse_checks.json')};completed={}
    for arm,use_wide in [('current',False),('wide',True)]:
        folder=dest/arm;folder.mkdir(exist_ok=True);reviews={};given=defaultdict(Counter);given_rows=[]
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
                with context_scope(b,use_wide):g,trace=review(ctx.dataset,at,side,pre,b.pt,b.stop,heads[name])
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
            b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];sources={}
            if use_wide:sources['wide_seed']=wide
            if not use_wide or not wide_checks[n]['changes']:sources.update(accepted=base,**completed)
            match=next((a for a,p in sources.items() if p[key]['grades']==g),None);check=match is not None and not sentinel
            if match is not None and not check:pred[key]={**sources[match][key],'replayed':False,'reused_from':match}
            else:
                r=predict(dict(dataset=market[key],sha256=m['sha']),models[name],heads[name],use_wide)
                assert (r['bar'],r['direction'],r['grades'])==(b['bar'],b['direction'],g)
                if check:assert r['research_horizon']==sources[match][key]['group'];sentinel=True
                pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=g,group=r['research_horizon'],replayed=True)
            save(path,pred)
        save(folder/'automatic_predictions.json',pred);save(folder/'context_reviews.json',reviews);completed[arm]=pred
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];w=wide[str(n)];x=score_case(b,cs);y=score_case(a,cs);z=score_case(w,cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],wide_exact=z['exact'],wide_flat=z['correct'],wide_group=w['group']==m['group'],vs_wide_gain=y['exact'] and not z['exact'],vs_wide_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
        save(folder/'automatic_score.json',dict(stats=stats,changes=changes));print(arm,'automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
