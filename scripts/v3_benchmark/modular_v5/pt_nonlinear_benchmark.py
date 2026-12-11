"""Fixed shallow nonlinear PT grading head on the exact cached nested design."""
import argparse
from dataclasses import replace
from pathlib import Path
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v4 import load,predict
from .research_runtime_v3 import context_scope
from .pt_grade import KEEP,PTPriorHead
from .pt_retained_witness import review


def run(study,source,out):
    dest=out/'PT非线性分级头';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json')
    assert ctl['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json')
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');designs=read(out/'PT评级去直接启动特征/training_designs.json')
    models={name:load(study,name) for name in sorted({r['profile'] for r in profiles.values()})};updated={};fits={}
    for name,b in models.items():
        rows=designs[name];allowed=set(b.pt['train_sources']);assert all(by[r['n']]['split']=='development' and by[r['n']]['cluster'] in allowed for r in rows)
        X=np.asarray([r['vector'] for r in rows])[:,KEEP];y=[r['y'] for r in rows]
        original=b.pt['grader'].model;repeated=clone(original).fit(X,y)
        for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
            for field in fields:
                if field=='classes_':np.testing.assert_array_equal(getattr(original[i],field),getattr(repeated[i],field))
                else:np.testing.assert_allclose(getattr(original[i],field),getattr(repeated[i],field),rtol=1e-12,atol=1e-12)
        head=make_pipeline(StandardScaler(),HistGradientBoostingClassifier(max_iter=100,learning_rate=.05,
            max_leaf_nodes=3,max_depth=2,max_bins=16,min_samples_leaf=8,l2_regularization=1.,
            class_weight='balanced',early_stopping=False,random_state=421)).fit(X,y)
        updated[name]=replace(b,pt={**b.pt,'grader':PTPriorHead(head)})
        fits[name]=dict(exact_original_LR_reproduced=True,cases=len(rows),classes=Counter(y),columns=len(KEEP),
            original_train_correct=int(sum(original.predict(X)==y)),new_train_correct=int(sum(head.predict(X)==y)))
        joblib.dump(dict(model=head,columns=list(KEEP),train_sources=sorted(allowed),spec_sha=digest(spec)),dest/f'{name}.joblib')
        print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==ctl['variant'];base=read(Path(ctl['predictions']));reviews={}
    def get(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in reviews:
            point=points['records'][key];name=profiles[str(n)]['profile'];b=updated[name];ctx=Context.freeze(market[str(n)],at,side)
            assert digest(ctx.dataset)==point['input_sha'] and by[n]['cluster'] not in b.pt['train_sources']
            with context_scope(models[name]):g,trace=review(ctx.dataset,at,side,point['pre_pt'],b.pt,b.stop,enabled=True,band_mode='candidate',close_tolerance=0)
            reviews[key]=dict(grades=g,trace=plain(trace))
        return reviews[key]
    given=defaultdict(Counter);rows=[]
    for c in cells:
        if c['dim']!='pt':continue
        n=c['n'];old=points['records'][f"{n}/{c['at']}_{c['side']}"]['grades']['pt'];new=get(n,c['at'],c['side'])['grades']['pt'];truth=c['reference']
        for scope in ('all',by[n]['split']):given[scope].update(total=1,old_correct=old==truth,new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
        rows.append(dict(n=n,old=old,new=new,reference=truth))
    save(dest/'given_pt_score.json',dict(stats=given,rows=rows));print('given',dict(given),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];changed=g!=b['grades'];check=not changed and not sentinel
        if changed or check:
            r=predict(dict(dataset=market[key],sha256=m['sha']),updated[name])
            assert (r['bar'],r['direction'],r['grades'])==(b['bar'],b['direction'],g)
            if check:assert r['research_horizon']==b['group'];sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=g,group=r['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        save(path,pred)
        if len(pred)%40==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'context_reviews.json',reviews)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
