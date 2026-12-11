"""One factor: append explicit prelaunch parent distribution facts to LK only."""
import argparse
from pathlib import Path
from collections import Counter, defaultdict
from unittest.mock import patch
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime import load,predict
from .forest_control import verify_forest
from .lk import measure,FEATURES
from .lk_prelaunch import FixedGrade
from core import teacher_v3_runtime as runtime
from v3_entry_events import DIMS,ORDER,STAGES,measure_entry
import v5_joint_replay as joint


def run(study,source,out):
    dest=out/'LK父窗分布事实';spec=read(dest/'spec.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json')
    samples=[c for c in cells if c['dim']=='lk'];profiles=read(study/'learned-events.json')
    bundles={name:load(study,name) for name in sorted({v['profile'] for v in profiles.values()})}
    cached={n:read(study/f'V5/features/{n:03}.json') for n in by}
    raw={(r['n'],r['at'],r['side']):r for r in read(out/'raw_head_baseline.json')['records']}
    base_features=joint.case_features;base_score=joint.score_entry;vectors={};geometry={}
    def observed(ds,at,side):
        ctx=Context.freeze(ds,at,side);key=(digest(ctx.dataset),side)
        if key not in geometry:
            parent=runtime.select_structure(dict(dataset=ctx.dataset,sha256=key[0]),side)['main']
            launch=at-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])+1
            parent=None if not parent else [parent[0],min(parent[1],launch-1)]
            if parent and parent[1]<parent[0]:parent=None
            c=Context.freeze(ds,at,side,parent,launch)
            r=measure(c);geometry[key]=dict(facts=r.facts,spans=r.spans,status=r.status,context_key=c.key)
        return geometry[key]['facts']['vector']
    def vector(n,at,side,keys):
        key=n,at,side
        if key not in vectors:
            ctx=Context.freeze(market[str(n)],at,side);entry=cached[n]['entries'].get(f'{at}_{side}')
            if entry:
                assert cached[n]['input_sha']==by[n]['sha'] and entry['sha']==digest(ctx.dataset)
                x=entry['x'];v=[x['shape_'+f] for f in keys]+[
                    (STAGES if d=='sf' else ORDER).get(x['v3_'+d+'_grade'],-1) for d in DIMS]
            else:v=base_features(market[str(n)],at,side,keys)['vector']
            vectors[key]=np.asarray(v,dtype=np.float32)
        return vectors[key]
    heads={};fits={};raw_rows=[]
    for name,b in bundles.items():
        base=b.original[0];allowed=set(base['train_clusters']);keys=base['features'];old=base['grades']['lk']
        train=sorted([c for c in samples if by[c['n']]['cluster'] in allowed],key=lambda c:(c['n'],f"{c['at']}_{c['side']}"))
        assert all(by[c['n']]['split']=='development' for c in train)
        X=[vector(c['n'],c['at'],c['side'],keys) for c in train];y=[c['reference'] for c in train]
        trees=verify_forest(old,X,y)
        augmented=[list(x)+observed(market[str(c['n'])],c['at'],c['side']) for x,c in zip(X,train)]
        head=clone(old).fit(np.asarray(augmented,dtype=np.float32),y);heads[name]=head
        assert head.get_params()==old.get_params()
        fits[name]=dict(reproduced_trees=trees,cases=len(train),clusters=len(allowed),
            old_train=int(sum(old.predict(X)==y)),new_train=int(sum(head.predict(augmented)==y)))
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),features=FEATURES),dest/f'{name}.joblib')
        for c in samples:
            n=c['n']
            if profiles[str(n)]['profile']!=name:continue
            assert by[n]['cluster'] not in allowed
            x=vector(n,c['at'],c['side'],keys);a=str(old.predict([x])[0]);assert a==raw[n,c['at'],c['side']]['grades']['lk']
            v=list(x)+observed(market[str(n)],c['at'],c['side']);new=str(head.predict([v])[0])
            raw_rows.append(dict(n=n,old=a,new=new,reference=c['reference'],split=by[n]['split']))
    raw_stats=defaultdict(Counter)
    for r in raw_rows:
        x=r['old']==r['reference'];y=r['new']==r['reference']
        for scope in ('all',r['split']):raw_stats[scope].update(total=1,old_correct=x,new_correct=y,gain=y and not x,loss=x and not y)
    save(dest/'raw_score.json',dict(stats=raw_stats,rows=raw_rows,fits=fits));print('raw',dict(raw_stats),flush=True)
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']));pred={};active=None;sentinel=False
    def features(ds,at,side,keys):
        r=base_features(ds,at,side,keys);r['lk_distribution']=observed(ds,at,side);return r
    def score(record,bundle,dl_override=None):
        v=list(record['vector'])+record['lk_distribution'];grade=str(active.predict([np.asarray(v,dtype=np.float32)])[0])
        updated={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(grade)}}
        return base_score(record,updated,dl_override)
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):
        for m in meta:
            n=m['n'];b=baseline[str(n)];name=profiles[str(n)]['profile'];bundle=bundles[name];active=heads[name]
            v=vector(n,b['bar'],b['direction'],bundle.original[0]['features'])
            a=str(bundle.original[0]['grades']['lk'].predict([v])[0])
            z=str(active.predict([np.asarray(list(v)+observed(market[str(n)],b['bar'],b['direction']),dtype=np.float32)])[0])
            check=a==z and not sentinel
            if a!=z or check:
                r=predict(dict(dataset=market[str(n)],sha256=m['sha']),bundle)
                assert (r['bar'],r['direction'])==(b['bar'],b['direction'])
                if check:
                    assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
                pred[str(n)]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
            else:pred[str(n)]={**b,'replayed':False}
            if len(pred)%30==0:
                save(dest/'partial_automatic_predictions.json',pred);print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=baseline[str(n)];a=pred[str(n)]
        x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):
            stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],
                old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],
                gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):
            changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'geometry_market_receipts.json',{'/'.join(k):v for k,v in geometry.items()})
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
