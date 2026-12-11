"""One-factor SF tree-capacity experiment with automatic scoring regardless of raw gain."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .forest_control import verify_forest
from .contracts import Context,digest,score_case
from .research_runtime import load,predict,ResearchBundle

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v3_entry_events import DIMS,ORDER,STAGES
from v5_joint_replay import case_features


def run(study,source,out):
    dest=out/'SF少数类叶支持/加权叶1';spec=read(dest/'spec.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    data=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    all_cells=read(study/'full-visits-cells.json');cells=[c for c in all_cells if c['dim']=='sf']
    cached={n:read(study/f'V5/features/{n:03}.json') for n in by}
    raw={(r['n'],r['at'],r['side']):r for r in read(out/'raw_head_baseline.json')['records']}
    models={name:load(study,name) for name in sorted({r['profile'] for r in profiles.values()})}
    vectors={}
    def vector(n,at,side,keys):
        k=n,at,side
        if k not in vectors:
            ctx=Context.freeze(data[str(n)],at,side);entry=cached[n]['entries'].get(f'{at}_{side}')
            if entry:
                assert cached[n]['input_sha']==by[n]['sha'] and entry['sha']==digest(ctx.dataset)
                x=entry['x'];v=[x['shape_'+f] for f in keys]+[
                    (STAGES if d=='sf' else ORDER).get(x['v3_'+d+'_grade'],-1) for d in DIMS]
            else:v=case_features(data[str(n)],at,side,keys)['vector']
            vectors[k]=np.asarray(v,dtype=np.float32)
        return vectors[k]
    heads={};records={};fits={}
    for name,bundle in models.items():
        base=bundle.original[0];groups=set(base['train_clusters']);keys=base['features']
        train=[c for c in cells if by[c['n']]['cluster'] in groups]
        train.sort(key=lambda c:(c['n'],f"{c['at']}_{c['side']}"))
        assert all(by[c['n']]['split']=='development' for c in train)
        old=base['grades']['sf'];assert old.class_weight is None and old.n_features_in_==83
        assert old.estimators_[0].tree_.weighted_n_node_samples[0]==len(train)
        X=[vector(c['n'],c['at'],c['side'],keys) for c in train];y=[c['reference'] for c in train]
        reproduced_trees=verify_forest(old,X,y)
        assert old.max_depth==3
        head=clone(old).set_params(min_samples_leaf=1,class_weight='balanced_subsample').fit(X,y);heads[name]=head
        changed_parameters=[k for k,v in old.get_params().items() if head.get_params()[k]!=v]
        assert set(changed_parameters)=={'min_samples_leaf','class_weight'}
        weighted_control=joblib.load(out/f'SF类别权重_排序复核/{name}.joblib')['model']
        verified_weighted_control_trees=verify_forest(weighted_control,X,y)
        fits[name]=dict(verified_weighted_control_trees=verified_weighted_control_trees,reproduced_trees=reproduced_trees,cases=len(train),classes=Counter(y),clusters=len({by[c['n']]['cluster'] for c in train}),
            old_train_correct=int(sum(a==b for a,b in zip(old.predict(X),y))),
            new_train_correct=int(sum(a==b for a,b in zip(head.predict(X),y))),
            old_train_predictions=Counter(map(str,old.predict(X))),new_train_predictions=Counter(map(str,head.predict(X))))
        joblib.dump(dict(model=head,train_clusters=sorted(groups),spec_sha=digest(spec)),dest/f'{name}.joblib')
        for c in cells:
            n=c['n']
            if profiles[str(n)]['profile']!=name:continue
            assert by[n]['cluster'] not in groups
            v=vector(n,c['at'],c['side'],keys);a=str(old.predict([v])[0]);b=str(head.predict([v])[0])
            assert a==raw[n,c['at'],c['side']]['grades']['sf']
            records[n]=dict(old=a,new=b,at=c['at'],side=c['side'],input_sha=c['input_sha'])
    save(dest/'raw_predictions.json',records)
    stats=defaultdict(Counter);changes=[]
    for c in cells:
        n=c['n'];r=records[n];x=r['old']==c['reference'];y=r['new']==c['reference']
        for scope in ('all',by[n]['split'],c['reference']):
            stats[scope].update(total=1,old_correct=x,new_correct=y,gain=y and not x,loss=x and not y)
            stats[scope]['predicted_'+r['new']]+=1
        if r['old']!=r['new']:changes.append(dict(n=n,split=by[n]['split'],old=r['old'],new=r['new'],reference=c['reference']))
    proceed=True  # Primary objective is automatic exact cases, never gated on raw SF accuracy.
    save(dest/'raw_score.json',dict(stats={k:{f:int(v) for f,v in z.items()} for k,z in stats.items()},
        changes=changes,fits=fits,automatic_integration=proceed))
    print('raw SF',dict(stats),flush=True)
    if not proceed:return
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']));pred={};sentinel=False
    altered={}
    for name,b in models.items():
        base=b.original[0];updated={**base,'grades':{**base['grades'],'sf':heads[name]}}
        altered[name]=ResearchBundle((updated,*b.original[1:]),b.stop,b.pt,name,'sf-leaf-加权叶1-trial')
    for m in meta:
        n=m['n'];b=baseline[str(n)];name=profiles[str(n)]['profile'];bundle=models[name]
        v=vector(n,b['bar'],b['direction'],bundle.original[0]['features'])
        old=str(bundle.original[0]['grades']['sf'].predict([v])[0]);new=str(heads[name].predict([v])[0])
        check=old==new and not sentinel
        if old!=new or check:
            a=predict(dict(dataset=data[str(n)],sha256=m['sha']),altered[name])
            assert (a['bar'],a['direction'])==(b['bar'],b['direction'])
            if check:assert (a['grades'],a['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[str(n)]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'],replayed=True)
        else:pred[str(n)]={**b,'replayed':False}
        if len(pred)%40==0:
            save(dest/'partial_automatic_predictions.json',pred);print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);auto_stats=defaultdict(Counter);changed=[]
    for m in meta:
        n=m['n'];cs=[c for c in all_cells if c['n']==n];b=baseline[str(n)];a=pred[str(n)]
        x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):
            auto_stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],
                old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],
                gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if b['grades']!=a['grades'] or b['group']!=a['group']:
            changed.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [auto_stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=auto_stats,changes=changed));print(dict(auto_stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
