"""Append one source-free parent-span fact to the exact original clock design."""
import argparse
import hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from dataclasses import replace,asdict
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span import assess,FEATURE
from .research_runtime_v8 import load,predict,VERSION
from .locator_relative import MarketClock
from .lk_ab_market_retention import score
from v3_event_locator import proposals


def verify_sources(spec):
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p


def collect_case(job):
    dataset,path=job;path=Path(path);coords,X=proposals(dataset);market_sha=digest(dataset)
    if path.exists():
        r=read(path);assert r['market_sha']==market_sha and r['coords']==[list(c) for c in coords] and r['feature']==FEATURE
        np.testing.assert_array_equal(r['original16'],X);return dict(path=str(path),rows=len(coords),reused=True)
    observations=[]
    for coord in coords:
        context=Context.freeze(dataset,coord[0],coord[1]);r=assess(context)
        observations.append(dict(at=coord[0],side=coord[1],status=r.status,facts=r.facts,spans=r.spans))
    save(path,dict(market_sha=market_sha,feature=FEATURE,coords=[list(c) for c in coords],original16=X.tolist(),observations=observations))
    return dict(path=str(path),rows=len(coords),reused=False)


def run(study,source,out,workers):
    dest=out/'入口启动前原父窗长度';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));collection=[]
    jobs=[]
    for m in meta:
        ds=market[str(m['n'])];assert digest(ds)==m['sha'];jobs.append((ds,str(dest/'market_facts'/f"{m['n']:03}.json")))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(collect_case,j) for j in jobs]
        for f in as_completed(futures):
            collection.append(f.result())
            if len(collection)%12==0:print('market parent facts',len(collection),'/',len(jobs),'rows',sum(r['rows'] for r in collection),flush=True)
    save(dest/'collection.json',collection);data={};factstats=Counter()
    for m in meta:
        r=read(dest/'market_facts'/f"{m['n']:03}.json");X=np.asarray(r['original16']);values=[o['facts']['value'] for o in r['observations']];data[str(m['n'])]=(r['coords'],X,np.column_stack((X,values)));factstats.update(rows=len(values),missing=sum(v==-1 for v in values))
    values=[float(v) for _,_,Z in data.values() for v in Z[:,-1]];assert len(set(values))>1
    save(dest/'feature_availability.json',dict(stats=factstats,distinct_values=len(set(values)),minimum=min(values),maximum=max(values),semantic='Raw pre-candidate geometry, before supervised PT parent extension. Missing -1 is not a DL failure.'))
    original_design=read(out/'入口连续外收单特征/training_designs.json');bundles={n:load(study,n) for n in original_design};heads={};fits={};designs={}
    for name,rows in original_design.items():
        b=bundles[name];base4=b.previous.previous.previous;allowed=set(base4.original[0]['train_clusters']);xx=[];zz=[];yy=[];ww=[]
        for r in rows:
            n=r['n'];assert by[n]['split']=='development' and r['source'] in allowed and by[n]['sha']==r['input_sha'];coords,X,Z=data[str(n)];assert coords==r['coords']
            xx.extend(X);zz.extend(Z);yy.extend(r['targets']);ww.extend(r['weights'])
        old=base4.original[0]['locator'];replica=clone(old).fit(xx,yy,sample_weight=ww)
        assert len(replica._predictors)==len(old._predictors)==65
        for a,z in zip(old._predictors,replica._predictors):
            assert len(a)==len(z)
            for p,q in zip(a,z):np.testing.assert_array_equal(p.nodes,q.nodes)
        np.testing.assert_allclose(old.predict_proba(xx),replica.predict_proba(xx),rtol=1e-12,atol=1e-12)
        path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(old).fit(zz,yy,sample_weight=ww);joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),extra_feature=FEATURE),path)
        assert head.get_params()==old.get_params();heads[name]=head;designs[name]=dict(original_training_order=[r['n'] for r in rows],original_design_sha=hashlib.sha256((out/'入口连续外收单特征/training_designs.json').read_bytes()).hexdigest(),rows=len(yy),positive=sum(yy),sample_weights_sha=digest(ww),targets_sha=digest(yy),old16_sha=digest(np.asarray(xx).tolist()),new17_sha=digest(np.asarray(zz).tolist()))
        fits[name]=dict(cases=len(rows),rows=len(yy),original65_tree_nodes_exact=True,original_probabilities_exact=True,columns=[16,17],train_clusters=sorted(allowed));print('fit',name,'cases',len(rows),'rows',len(yy),flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs)
    choices={}
    for m in meta:
        key=str(m['n']);name=profiles[key]['profile'];assert m['cluster'] not in fits[name]['train_clusters'];coords,X,Z=data[key];b4=bundles[name].previous.previous.previous;oldprob=b4.original[0]['locator'].predict_proba(X);oldindex=int(oldprob[:,1].argmax());assert coords[oldindex][:2]==[base[key]['bar'],base[key]['direction']]
        probabilities=heads[name].predict_proba(Z);i=int(probabilities[:,1].argmax());choices[key]=dict(bar=coords[i][0],direction=coords[i][1],old=coords[oldindex][:2],parent_bars=float(Z[i,-1]),old_parent_bars=float(Z[oldindex,-1]),score=float(probabilities[i,1]),profile=name)
    save(dest/'market_clocks.json',choices);print('clocks sealed',sum((a['bar'],a['direction'])!=tuple(a['old']) for a in choices.values()),flush=True)
    # Scoring happens after every market-only clock has been sealed.
    cells=read(study/'full-visits-cells.json');clockstats=defaultdict(Counter)
    for m in meta:
        cs=[c for c in cells if c['n']==m['n']];a=choices[str(m['n'])];old=tuple(a['old']);new=(a['bar'],a['direction']);x=all(old==(c['at'],c['side']) for c in cs);y=all(new==(c['at'],c['side']) for c in cs)
        for scope in ('all',m['split']):clockstats[scope].update(cases=1,old_all_clocks=x,new_all_clocks=y,gain=y and not x,loss=x and not y,changed=new!=old,old_cells=sum(old==(c['at'],c['side']) for c in cs),new_cells=sum(new==(c['at'],c['side']) for c in cs))
    save(dest/'clock_score.json',dict(stats=clockstats,scope='Market-selected clocks; no grade accuracy or final opportunity acceptance implied'));print('clock score',dict(clockstats),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        a=choices[key];old=base[key];same=(a['bar'],a['direction'])==(old['bar'],old['direction']);check=same and not sentinel
        if same and not check:r={**old,'replayed':False,'reused_from':'recipe8_same_clock'}
        else:
            name=a['profile'];b8=bundles[name];coords,X,Z=data[key];prob=heads[name].predict_proba(Z);b7=b8.previous;b5=b7.previous;b4=b5.previous
            altered4=replace(b4,original=({**b4.original[0],'locator':MarketClock(X,prob)},*b4.original[1:]));altered8=replace(b8,previous=replace(b7,previous=replace(b5,previous=altered4)))
            result=predict(dict(dataset=market[key],sha256=m['sha']),altered8);assert (result['bar'],result['direction'])==(a['bar'],a['direction'])
            if check:assert (result['grades'],result['research_horizon'])==(old['grades'],old['group']);sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,lk_AB15_input_calls=result['lk_AB15_input_calls'])
            print('full inference',m['n'],a['old'],'->',[a['bar'],a['direction']],flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(dest/'automatic_score.json',scores);print('automatic',dict(scores['stats']),flush=True)
    verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    p.add_argument('--workers',type=int,default=3)
    run(**vars(p.parse_args()))
