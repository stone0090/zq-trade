"""Source-disjoint PT head feature ablation with exact legacy-design checks."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import Context,digest,score_case
from .pt_grade import KEEP,PTPriorHead
from .lk_prelaunch import bundles

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v5_bound_excursion_replay import prepare,train
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts
from v5_witness_market_replay import review,infer


def proposal(prob,old):
    if max(prob,1-prob)<.75:return old
    return 'B' if prob>.5 else 'A'


def run(study,source,out):
    trial=study/'V5/连续性核验';dest=out/'PT评级去直接启动特征'
    spec=read(dest/'spec.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};data=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');cells=read(study/'full-visits-cells.json')
    previous={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    baseline=read(trial/'父结构独立退离与前置否决/单路全库行情推理.json')
    given={r['n']:r['values'] for r in read(trial/'父结构独立退离与前置否决/单路及给定入口计分.json')['details']}
    references=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    model_bundles=bundles(trial);cache={};ctx={}
    for m in meta:
        n=m['n'];ds=data[str(n)];assert digest(ds)==m['sha']
        for k in previous[n]['values']:
            pair=prepare(ds,k,wick=True)
            if pair:
                cache[n,k]=pair;at,side=k.split('_')
                ctx[n,k]=facts(ds['bars'][:int(at)+1],side)
    examples=[]
    for r in references:
        n=r['n'];p=parents[n];key=f"{p['at']}_long";opts,unit=cache[n,key]
        examples.append(dict(n=n,cluster=r['cluster'],opts=opts,unit=unit,
            truth=r['arms']['given_both']['band'],target=r['target'],known=r['arms']['given_both']['x']))
    targets=[(c['n'],f"{c['at']}_{c['side']}",c['reference']) for c in cells if c['dim']=='pt'
        and c['reference'] in ('A','B') and by[c['n']]['split']=='development'
        and (c['n'],f"{c['at']}_{c['side']}") in cache]
    heads={};designs={};fits={};altered={}
    for name,(original,stop,head) in model_bundles.items():
        groups=set(head['train_sources']);inside=[r for r in targets if by[r[0]]['cluster'] in groups]
        design={}
        for blocked in sorted({by[n]['cluster'] for n,_,_ in inside}):
            path=dest/f"inner-{name}-{blocked[:16]}.joblib"
            identity=digest(dict(groups=sorted(groups-{blocked}),examples=references,
                cache_keys=sorted(f'{n}/{k}' for n,k in cache),blocked=blocked))
            if path.exists():
                saved=joblib.load(path)
                if saved['identity']!=identity:raise ValueError('Stale inner selector cache')
                rank=saved['model']
            else:
                rank=train(examples,groups-{blocked})[0]
                joblib.dump(dict(model=rank,identity=identity),path)
            for n,k,y in inside:
                if by[n]['cluster']==blocked:design[n,k]=evidence(cache[n,k],rank)+ctx[n,k]
        X=np.asarray([design[n,k] for n,k,y in inside]);y=[y for n,k,y in inside]
        assert X.shape[1]==66
        scaler=head['grader'].named_steps['standardscaler']
        np.testing.assert_allclose(X.mean(axis=0),scaler.mean_,rtol=1e-10,atol=1e-10)
        np.testing.assert_allclose(X.var(axis=0),scaler.var_,rtol=1e-10,atol=1e-10)
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.05,class_weight='balanced',max_iter=600))
        model.fit(X[:,KEEP],y);bridge=PTPriorHead(model);heads[name]={**head,'grader':bridge}
        altered[name]=(original,stop,heads[name])
        joblib.dump(dict(model=model,columns=list(KEEP),train_sources=sorted(groups),spec_sha=digest(spec)),dest/f'{name}.joblib')
        designs[name]=[dict(n=n,key=k,y=y,vector=design[n,k]) for n,k,y in inside]
        fits[name]=dict(cases=len(inside),classes=Counter(y),clusters=len({by[n]['cluster'] for n,k,y in inside}),legacy_design_verified=True)
        print('fitted',name,len(inside),flush=True)
    save(dest/'training_designs.json',designs)
    updated={};trace={}
    for m in meta:
        n=m['n'];name=profiles[str(n)]['profile'];_,stop,head=model_bundles[name]
        assert m['cluster'] not in head['train_sources']
        for k,row in previous[n]['values'].items():
            old=row['paired'];new=given[n][k];detail={}
            if (n,k) in cache and old['pt'] in ('A','B'):
                X=evidence(cache[n,k],head['selector'])+ctx[n,k]
                old_p=float(head['grader'].predict_proba([X])[0,list(head['grader'].classes_).index('B')])
                new_p=float(heads[name]['grader'].predict_proba([X])[0,list(heads[name]['grader'].classes_).index('B')])
                potential=proposal(new_p,old['pt']);reused=potential==new['pt']
                if not reused:
                    at,side=k.split('_');new,detail=review(data[str(n)],int(at),side,old,heads[name],stop)
                detail.update(old_pB=old_p,new_pB=new_p,decision_equivalent=reused)
            updated[n,k]=new;trace[f'{n}/{k}']=detail
    pred={};sentinel=False
    for m in meta:
        n=m['n'];b=baseline[str(n)];key=f"{b['bar']}_{b['direction']}";name=profiles[str(n)]['profile']
        changed=updated[n,key]!=b['grades'];check=not changed and not sentinel
        if changed or check:
            a=infer(dict(dataset=data[str(n)],sha256=m['sha']),*altered[name])
            assert (a['bar'],a['direction'],a['entry_sha'])==(b['bar'],b['direction'],b['entry_sha'])
            assert a['grades']==updated[n,key]
            if check:
                assert a['research_horizon']==b['research_horizon'];sentinel=True
            pred[str(n)]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'],replayed=True)
        else:pred[str(n)]=dict(bar=b['bar'],direction=b['direction'],grades=b['grades'],group=b['research_horizon'],replayed=False)
        if len(pred)%40==0:
            save(dest/'partial_predictions.json',pred);print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',trace)
    stats=defaultdict(Counter);rows=[];reference_stats=defaultdict(Counter)
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=baseline[str(n)];a=pred[str(n)]
        x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):
            stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],
                old_flat=x['correct'],new_flat=y['correct'],old_group=b['research_horizon']==m['group'],
                new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:
            if c['dim']!='pt':continue
            k=f"{c['at']}_{c['side']}";old=given[n][k]['pt'];new=updated[n,k]['pt'];truth=c['reference']
            for scope in ('all',m['split'],truth):reference_stats[scope].update(total=1,old_correct=old==truth,
                new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
        if b['grades']!=a['grades'] or b['research_horizon']!=a['group']:
            rows.append(dict(n=n,symbol=m['symbol'],split=m['split'],old=b['grades'],new=a['grades'],
                old_exact=x['exact'],new_exact=y['exact'],old_group=b['research_horizon'],new_group=a['group'],reference_group=m['group']))
    assert (stats['all']['old_exact'],stats['all']['old_flat'],stats['all']['old_group'])==(45,310,126)
    save(dest/'score.json',dict(stats=stats,reference_pt=reference_stats,changes=rows,fits=fits));print(dict(stats));print('PT',dict(reference_stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
