"""One inference-only candidate-center factor; keep all70 fitted models fixed."""
import argparse
import hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import Counter,defaultdict
from unittest.mock import patch
import numpy as np
from .audit import read,save
from .contracts import Context,digest,score_case
from . import clock_reaction_price_tie as facts
from .clock_band_relative_layer import proposals as band_proposals,predict
from .clock_measured_gate import choose
from .research_runtime_v10 import load,VERSION
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def collect_case(job):
    ds,rawpath,oldpath,path,spec_sha,centers=job;rawpath=Path(rawpath);oldpath=Path(oldpath);path=Path(path);raw=read(rawpath);old=read(oldpath);assert raw['coords']==old['coords'] and digest(ds)==raw['market_sha']==old['market_sha']
    if path.exists():
        r=read(path);assert r['spec_sha']==spec_sha and r['market_sha']==digest(ds) and r['raw_parent_cache_sha']==hashlib.sha256(rawpath.read_bytes()).hexdigest();return dict(path=str(path),rows=len(r['coords']),reused=True)
    observations=[]
    for coord,parent_record,previous in zip(raw['coords'],raw['observations'],old['observations']):
        at,side=coord[:2];ctx=Context.freeze(ds,at,side);assert ctx.key==previous['context_key'];captured=[]
        def record(context,parent,launch):
            r=band_proposals(context,parent,launch,centers);captured.extend(r);return r
        with patch.object(facts,'proposals',record):r=facts.measure(ctx,parent_record['spans']['parent'])
        sign=1 if side=='long' else -1;old_count=sum(v['rule']=='frozen_geometry_numeric_grid1e-9units_v2' for v in captured)
        assert old_count==previous['facts'].get('proposal_count',0),'Original proposal pool changed'
        hypotheses=[dict(center=float(sign*v['center']),band=sorted(float(sign*x) for x in v['band']),pivots=v['pivots'],new=v['rule']!='frozen_geometry_numeric_grid1e-9units_v2') for v in captured]
        observations.append(dict(at=at,side=side,status=r.status,context_key=r.context_key,facts=r.facts,spans=r.spans,hypotheses=hypotheses,old_proposal_count=old_count,old_status=previous['status'],old_value=previous['facts']['value']))
    save(path,dict(market_sha=digest(ds),spec_sha=spec_sha,raw_parent_cache_sha=hashlib.sha256(rawpath.read_bytes()).hexdigest(),old_fact_cache_sha=hashlib.sha256(oldpath.read_bytes()).hexdigest(),coords=raw['coords'],observations=observations,feature=facts.FEATURE))
    return dict(path=str(path),rows=len(observations),reused=False)


def collect(study,source,out,workers,centers):
    dest=out/('时点相对层级过滤_'+centers);spec=read(dest/'spec.json');verify_sources(spec);meta=read(study/'manifest.json');market=read(source/'读图行情.json');jobs=[];receipts=[]
    for m in meta:
        n=m['n'];ds=market[str(n)];assert digest(ds)==m['sha'];jobs.append((ds,str(out/'入口启动前原父窗长度/market_facts'/f'{n:03}.json'),str(out/'入口几何反应价距离_单位化并列/market_facts'/f'{n:03}.json'),str(dest/'market_facts'/f'{n:03}.json'),digest(spec),centers))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(collect_case,j) for j in jobs]
        for f in as_completed(futures):
            receipts.append(f.result())
            if len(receipts)%12==0:print('facts',len(receipts),'/',len(jobs),'rows',sum(r['rows'] for r in receipts),flush=True)
    save(dest/'collection.json',receipts);stats=defaultdict(Counter)
    for m in meta:
        r=read(dest/'market_facts'/f"{m['n']:03}.json")
        for o in r['observations']:
            for scope in ['all',m['split'],o['side']]:stats[scope].update(rows=1,old_available=o['old_status']=='measured',new_available=o['status']=='measured',added_price_objects=len(o['hypotheses'])-o['old_proposal_count'],selected_value_changed=o['old_value']!=o['facts']['value'])
    save(dest/'availability.json',dict(stats=stats,scope='All market facts sealed before label comparison; coverage and availability, not automatic accuracy. New midpoint objects only in clock fact, PT rating pool unchanged.'));verify_sources(spec);print('availability',dict(stats),flush=True)


def infer(study,source,out,centers):
    dest=out/('时点相对层级过滤_'+centers);spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    assert read(dest/'stress.json')['failures']==[]
    meta=read(study/'manifest.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));bundles={n:load(study,n) for n in {r['profile'] for r in profiles.values()}};clocks={}
    for m in meta:
        key=str(m['n']);b=bundles[profiles[key]['profile']];base4=b.previous.previous.previous.previous.previous;assert m['cluster'] not in base4.original[0]['train_clusters'];raw=read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json");new=read(dest/'market_facts'/f"{m['n']:03}.json");assert raw['coords']==new['coords'];X=np.asarray(raw['original16']);extra=np.asarray([np.nan if o['facts']['value'] is None else o['facts']['value'] for o in new['observations']]);oldp=base4.original[0]['locator'].predict_proba(X);newp=b.clock_head.predict_proba(np.column_stack((X,extra)));g=choose(oldp,newp,extra);coords=raw['coords'];clocks[key]={**g,'legacy_clock':coords[g['legacy_index']][:2],'proposed_clock':coords[g['proposed_index']][:2],'selected_clock':coords[g['index']][:2],'baseline_clock':[base[key]['bar'],base[key]['direction']]}
    save(dest/'market_clocks.json',clocks)
    # These sources have the same65 grading heads/recipe9 and same input. Only
    # their locator choice differs; probabilities are not grading inputs.
    sources=[('primary_recipe10',base),('completed_midpoint_q75',read(out/'时点价带中心交集候选/automatic_predictions.json')),('new_training_old_pool',read(out/'时点中心候选训练输入对齐2x2/new_train_old_pool/automatic_predictions.json')),('new_training_new_pool',read(out/'时点中心候选训练输入对齐2x2/new_train_new_pool/automatic_predictions.json')),('recipe9_before_phase39',read(Path(read(out/'preserved_controls/recipe9_before_phase39.json')['predictions']))),('completed_augmented_clock',read(out/'入口几何反应价距离_单位化并列/automatic_predictions.json'))]
    cells=read(study/'full-visits-cells.json');path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        g=clocks[key];clock=g['selected_clock'];same=next(((name,p[key]) for name,p in sources if [p[key]['bar'],p[key]['direction']]==clock),None);check=same is not None and not sentinel
        if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
        else:
            result=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],centers);assert [result['bar'],result['direction']]==clock
            if check:assert (result['grades'],result['research_horizon'])==(same[1]['grades'],same[1]['group']);sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full',m['n'],g['baseline_clock'],'->',clock,flush=True)
        r={**r,'clock_evidence_gate':{k:v for k,v in g.items() if k!='baseline_clock'}};pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);ledger=[];clockstats=defaultdict(Counter);shorts=[]
    for m in meta:
        key=str(m['n']);a=pred[key];b=base[key];cs=[c for c in cells if c['n']==m['n']];x=score_case(b,cs);y=score_case(a,cs);oldclock=[b['bar'],b['direction']];newclock=[a['bar'],a['direction']];changed=oldclock!=newclock;xo=all(oldclock==[c['at'],c['side']] for c in cs);yn=all(newclock==[c['at'],c['side']] for c in cs)
        for scope in ['all',m['split']]:clockstats[scope].update(cases=1,old_all_clocks=xo,new_all_clocks=yn,gain=yn and not xo,loss=xo and not yn,changed=changed)
        if changed or b['grades']!=a['grades'] or b['group']!=a['group']:ledger.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits']))
        if any(c['side']=='short' for c in cs):shorts.append(dict(n=m['n'],split=m['split'],reference_clocks=sorted(set((c['at'],c['side']) for c in cs)),old_clock=oldclock,new_clock=newclock,old_hits=x['hits'],new_hits=y['hits']))
    scores['changes']=ledger;assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(dest/'automatic_score.json',scores);save(dest/'clock_score.json',dict(stats=clockstats));save(dest/'short_reference_score.json',shorts);verify_sources(spec);print('automatic',scores['stats'],flush=True);print('clock',clockstats,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['study','source','out']:p.add_argument(name,type=Path)
    p.add_argument('--centers',choices=['peak','midpoint'],required=True);p.add_argument('--stage',choices=['collect','infer'],required=True);p.add_argument('--workers',type=int,default=3);args=p.parse_args();stage=args.stage;del args.stage
    if stage=='collect':collect(**vars(args))
    else:del args.workers;infer(**vars(args))
