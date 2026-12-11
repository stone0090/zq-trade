"""Add one geometric price fact to the exact old clock training design."""
import argparse
import hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from dataclasses import replace
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .clock_reaction_price_tie import measure,assess,FEATURE
from .research_runtime_v9 import load,predict,VERSION
from .locator_relative import MarketClock
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score
from v3_event_locator import proposals


def collect_case(job):
    ds,oldpath,path,spec_sha=job;oldpath=Path(oldpath);path=Path(path);old=read(oldpath);assert old['market_sha']==digest(ds)
    coords,X=proposals(ds);assert [list(c) for c in coords]==old['coords'];np.testing.assert_array_equal(X,old['original16'])
    if path.exists():
        r=read(path);assert r['market_sha']==digest(ds) and r['spec_sha']==spec_sha and r['raw_parent_cache_sha']==hashlib.sha256(oldpath.read_bytes()).hexdigest();return dict(path=str(path),rows=len(coords),reused=True)
    original_path=path.parent.parent.parent/'入口几何反应价距离/market_facts'/path.name;original=read(original_path);assert original['coords']==old['coords']
    observations=[]
    for coord,o,prior_observation in zip(coords,old['observations'],original['observations']):
        at,side=coord[:2];assert (at,side)==(o['at'],o['side']) and o['facts']['measurement_cutoff']==at-1
        if prior_observation['status']=='missing_evidence':
            observations.append({**prior_observation,'reused_from':str(original_path)});continue
        prior=Context.freeze(ds,at-1,side);assert digest(prior.dataset)==o['facts']['input_sha'];ctx=Context.freeze(ds,at,side);result=measure(ctx,o['spans']['parent'])
        observations.append(dict(at=at,side=side,status=result.status,context_key=result.context_key,facts=result.facts,spans=result.spans))
    save(path,dict(market_sha=digest(ds),spec_sha=spec_sha,raw_parent_cache_sha=hashlib.sha256(oldpath.read_bytes()).hexdigest(),coords=old['coords'],observations=observations,feature=FEATURE,original_fact_cache=str(original_path),original_fact_cache_sha=hashlib.sha256(original_path.read_bytes()).hexdigest(),missing_rows_reused=sum(o['status']=='missing_evidence' for o in observations)))
    return dict(path=str(path),rows=len(coords),reused=False)


def collect(study,source,out,workers):
    dest=out/'入口几何反应价距离_单位化并列';spec=read(dest/'spec.json');verify_sources(spec);market=read(source/'读图行情.json');meta=read(study/'manifest.json');jobs=[];receipts=[]
    for m in meta:
        n=m['n'];ds=market[str(n)];assert digest(ds)==m['sha'];jobs.append((ds,str(out/'入口启动前原父窗长度/market_facts'/f'{n:03}.json'),str(dest/'market_facts'/f'{n:03}.json'),digest(spec)))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(collect_case,j) for j in jobs]
        for f in as_completed(futures):
            receipts.append(f.result())
            if len(receipts)%12==0:print('facts',len(receipts),'/',len(jobs),'rows',sum(r['rows'] for r in receipts),flush=True)
    save(dest/'collection.json',receipts);counts=defaultdict(Counter);by={}
    for m in meta:
        r=read(dest/'market_facts'/f"{m['n']:03}.json");by[m['n']]=r
        for o in r['observations']:
            for scope in ['all',m['split'],o['side']]:counts[scope].update(rows=1,available=o['status']=='measured',missing=o['status']!='measured')
    # Only after all market facts are sealed, count availability at existing
    # reference clocks. No reference determines a proposal, parent or value.
    refcounts=defaultdict(Counter)
    for file in (study/'entries').glob('*.json'):
        ref=read(file);r=by[ref['n']];i=next((i for i,c in enumerate(r['coords']) if c[:2]==[ref['endpoint'],ref['side']]),None)
        if i is not None:refcounts[ref['side']].update(references=1,available=r['observations'][i]['status']=='measured')
    save(dest/'availability.json',dict(candidates=counts,reference_clock_availability=refcounts,scope='Market facts sealed first; availability is not grade or coordinate accuracy. All original training rows remain, missing maps to native HGB NaN.'));verify_sources(spec);print('availability',dict(counts),flush=True)


def install_clock(bundle,oldX,prob):
    b8=bundle.previous;b7=b8.previous;b5=b7.previous;b4=b5.previous
    altered4=replace(b4,original=({**b4.original[0],'locator':MarketClock(oldX,prob)},*b4.original[1:]))
    return replace(bundle,previous=replace(b8,previous=replace(b7,previous=replace(b5,previous=altered4))))


def fit(study,source,out):
    dest=out/'入口几何反应价距离_单位化并列';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[56,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));old_design=read(out/'入口连续外收单特征/training_designs.json');verified_design=read(out/'入口启动前原父窗长度/training_designs.json');verified_fit=read(out/'入口启动前原父窗长度/fit_verification.json');data={}
    assert read(dest/'stress.json')['new_fact_failures']==[]
    all_stress=read(dest/'all_available_stress.json');assert all_stress['failures']==[] and all_stress['checks']['rows']==772
    for m in meta:
        key=str(m['n']);old=read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json");r=read(dest/'market_facts'/f"{m['n']:03}.json");assert old['coords']==r['coords'];X=np.asarray(old['original16']);values=[o['facts']['value'] for o in r['observations']];Z=np.column_stack((X,np.asarray([np.nan if v is None else v for v in values],dtype=float)));data[key]=(r['coords'],X,Z)
    bundles={name:load(study,name) for name in old_design};heads={};fits={};designs={}
    for name,rows in old_design.items():
        b4=bundles[name].previous.previous.previous.previous;allowed=set(b4.original[0]['train_clusters']);xx=[];zz=[];yy=[];ww=[];available=Counter()
        assert set(verified_fit[name]['train_clusters'])==allowed and verified_fit[name]['original65_tree_nodes_exact'] and verified_fit[name]['original_probabilities_exact']
        for r in rows:
            n=r['n'];assert by[n]['split']=='development' and by[n]['cluster']==r['source'] and r['source'] in allowed;coords,X,Z=data[str(n)];assert coords==r['coords'];xx.extend(X);zz.extend(Z);yy.extend(r['targets']);ww.extend(r['weights'])
            for i,y in enumerate(r['targets']):available.update(rows=1,present=bool(np.isfinite(Z[i,-1])),positive=bool(y),positive_present=bool(y and np.isfinite(Z[i,-1])))
        prior=verified_design[name];assert prior['original_training_order']==[r['n'] for r in rows]
        assert (prior['old16_sha'],prior['targets_sha'],prior['sample_weights_sha'])==(digest(np.asarray(xx).tolist()),digest(yy),digest(ww))
        original=b4.original[0]['locator'];path=dest/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(original).fit(zz,yy,sample_weight=ww);joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),extra_feature=FEATURE,missing='native_nan'),path)
        assert head.get_params()==original.get_params();heads[name]=head
        stable17=[[None if not np.isfinite(v) else float(v) for v in row] for row in zz]
        designs[name]={**prior,'new17_sha':digest(stable17),'feature':FEATURE,'missing_encoding':'native_nan'};fits[name]=dict(cases=len(rows),rows=len(yy),availability=available,old325_tree_receipt_reused=True,old16_targets_weights_order_exact=True,columns=[16,17],train_clusters=sorted(allowed));print('fit',name,len(rows),available,flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs);choices={}
    for m in meta:
        key=str(m['n']);name=profiles[key]['profile'];assert m['cluster'] not in fits[name]['train_clusters'];coords,X,Z=data[key];b4=bundles[name].previous.previous.previous.previous;oldprob=b4.original[0]['locator'].predict_proba(X);j=int(oldprob[:,1].argmax());assert coords[j][:2]==[base[key]['bar'],base[key]['direction']];prob=heads[name].predict_proba(Z);i=int(prob[:,1].argmax())
        choices[key]=dict(bar=coords[i][0],direction=coords[i][1],old=coords[j][:2],score=float(prob[i,1]),profile=name,new_fact=None if not np.isfinite(Z[i,-1]) else float(Z[i,-1]))
    save(dest/'market_clocks.json',choices);print('clocks sealed',sum([r['bar'],r['direction']]!=r['old'] for r in choices.values()),flush=True)
    # Scoring after all choices are sealed. New complete executions retain the
    # full recipe9 wrapper, including price-object and retained-body policies.
    cells=read(study/'full-visits-cells.json');path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        a=choices[key];old=base[key];same=[a['bar'],a['direction']]==[old['bar'],old['direction']];check=same and not sentinel
        if same and not check:r={**old,'replayed':False,'reused_from':'recipe9_same_clock_and_all_grade_heads'}
        else:
            coords,X,Z=data[key];prob=heads[a['profile']].predict_proba(Z);result=predict(dict(dataset=market[key],sha256=m['sha']),install_clock(bundles[a['profile']],X,prob));assert [result['bar'],result['direction']]==[a['bar'],a['direction']]
            if check:assert (result['grades'],result['research_horizon'])==(old['grades'],old['group']);sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full',m['n'],a['old'],'->',[a['bar'],a['direction']],flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);ledger=[];clockstats=defaultdict(Counter);shorts=[]
    for m in meta:
        key=str(m['n']);old=base[key];a=pred[key];cs=[c for c in cells if c['n']==m['n']];x=score_case(old,cs);y=score_case(a,cs);oldclock=[old['bar'],old['direction']];newclock=[a['bar'],a['direction']];refs=sorted(set((c['at'],c['side']) for c in cs));changed=oldclock!=newclock;xo=all(oldclock==[c['at'],c['side']] for c in cs);yn=all(newclock==[c['at'],c['side']] for c in cs)
        for scope in ['all',m['split']]:clockstats[scope].update(cases=1,old_all_clocks=xo,new_all_clocks=yn,gain=yn and not xo,loss=xo and not yn,changed=changed)
        if changed or old['grades']!=a['grades'] or old['group']!=a['group']:ledger.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=old,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits']))
        if any(c['side']=='short' for c in cs):shorts.append(dict(n=m['n'],split=m['split'],reference_clocks=refs,old_clock=oldclock,new_clock=newclock,old_hits=x['hits'],new_hits=y['hits']))
    scores['changes']=ledger;assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(dest/'automatic_score.json',scores);save(dest/'clock_score.json',dict(stats=clockstats));save(dest/'short_reference_score.json',shorts);verify_sources(spec);print('automatic',scores['stats'],flush=True);print('clock',dict(clockstats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    p.add_argument('--stage',choices=['collect','fit'],required=True);p.add_argument('--workers',type=int,default=3);args=p.parse_args();stage=args.stage;del args.stage
    if stage=='collect':collect(**vars(args))
    else:del args.workers;fit(**vars(args))
