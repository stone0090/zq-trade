"""Source-nested matched-cohort LK15 versus actual-market-price LK22."""
import argparse,hashlib
from pathlib import Path
from dataclasses import replace
from collections import Counter,defaultdict
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .clock_cohort_coverage import clock_layers
from .clock_parent_span_benchmark import verify_sources
from .research_runtime_v12 import load
from .research_runtime_v3 import context_scope
from .lk_partial import observe
from . import lk_market_price as M
from .lk_ab_partial_runtime import evaluate,pick
from .lk_c_evidence import evaluate as evaluate_C,should_veto
from .lk_ab_market_retention import score
from .dl_same_band_bridge import candidate_scope as bridge_scope
from .dl_preserved_veto import install as install_DL
from .dl_feature_scope_benchmark import point as old_point

ARMS={'AB22_C15':(True,False),'AB15_C22':(False,True),'AB22_C22':(True,True)}

def point(ds,at,side,bundle,AB,C):
    state={};receipts=[];modified=M.install_models(bundle,AB,C,state);b11,b10,*_=clock_layers(modified);selector=clock_layers(modified)[-1].pt['selector']
    with M.candidate_scope(selector,state,receipts),bridge_scope(selector,'close_bridge'):
        changed=install_DL(b10,b11.DL_model,'no_both');result,_=old_point(ds,at,side,changed)
    assert len(receipts)==1
    return result,receipts[0]

def run(study,source,out,collect_only=False):
    dest=out/'LK市场父窗绑定实际价带';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[59,325,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];design=read(out/'LK独立C训练父窗对齐/training_designs.json');ABdesign=read(out/'LK当前市场AB部分观测对照/training_designs.json')['partial15'];bundles={name:load(study,name) for name in design};nested={r['path']:r for r in read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json')};selectors={};training={}
    for path,r in nested.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==r['sha256'];assert r['blocked'] not in r['train_clusters'];selectors[path]=joblib.load(path)['model']
    for name,cohorts in design.items():
        path=dest/f'training_{name}.json'
        if path.exists():training[name]=read(path);continue
        b4=clock_layers(bundles[name])[-1];allowed=set(b4.original[0]['train_clusters']);rows=[]
        for row in cohorts['all_market']:
            assert by[row['n']]['split']=='development' and row['cluster'] in allowed
            receipt=nested[row['selector_path']];assert receipt['outer']==name and receipt['blocked']==row['cluster'] and set(receipt['train_clusters'])==allowed-{row['cluster']}
            inner=replace(b4,pt={**b4.pt,'selector':selectors[row['selector_path']]});ctx=Context.freeze(market[str(row['n'])],row['at'],row['side']);assert digest(ctx.dataset)==row['input_sha']
            with context_scope(inner):
                obs=observe(ctx.dataset,ctx.at,ctx.side);assert obs==row['market_observation'];r=M.produce_from_observed(ctx,obs,inner.pt['selector'])
            rows.append(dict(n=row['n'],at=row['at'],side=row['side'],input_sha=row['input_sha'],cluster=row['cluster'],reference_lk=row['reference_lk'],target_C=row['target_C'],selector_path=row['selector_path'],result=plain(dict(status=r.status,facts=r.facts,spans=r.spans))))
        training[name]=rows;save(path,rows);print('collected',name,len(rows),Counter(r['result']['facts'].get('price_available') for r in rows),flush=True)
    path=dest/'partial_context_facts.json';facts=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in facts:continue
        n=key.split('/')[0];b4=clock_layers(bundles[profiles[n]['profile']])[-1];assert by[int(n)]['cluster'] not in b4.original[0]['train_clusters'];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha']
        with context_scope(b4):
            obs=observe(ctx.dataset,ctx.at,ctx.side);assert obs==p['lk_AB15_observation'];r=M.produce_from_observed(ctx,obs,b4.pt['selector'])
        facts[key]=plain(dict(context_key=ctx.key,status=r.status,facts=r.facts,spans=r.spans));save(path,facts)
        if len(facts)%30==0:print('contexts',len(facts),flush=True)
    save(dest/'context_facts.json',facts);coverage=dict(training={n:dict(rows=len(rs),price=Counter(str(r['result']['facts'].get('price_available')) for r in rs)) for n,rs in training.items()},contexts=dict(rows=len(facts),price=Counter(str(r['facts'].get('price_available')) for r in facts.values())))
    save(dest/'coverage.json',coverage);print('coverage',coverage,flush=True);verify_sources(spec)
    if collect_only:return
    # The matched-cohort fitting rule is frozen before fitting: all360 rows must have actual price context.
    assert all(r['result']['facts'].get('price_available') for rs in training.values() for r in rs)
    heads={};fits={}
    for name,rows in training.items():
        _,_,_,b8,b7,*_=clock_layers(bundles[name]);heads[name]={}
        for kind,old in [('AB',b8.AB_model),('C',b7.C_model)]:
            chosen=[r for r in rows if kind=='C' or r['reference_lk'] in ('A','B')]
            if kind=='AB':assert [(r['n'],r['at'],r['side']) for r in chosen]==[(r['n'],r['at'],r['side']) for r in ABdesign[name]]
            X=np.asarray([[r['result']['facts']['observation']['facts'][k] for k in M.OLD] for r in chosen]);y=[r['target_C'] if kind=='C' else r['reference_lk'] for r in chosen];replica=clone(old).fit(X,y)
            np.testing.assert_array_equal(old[0].mean_,replica[0].mean_);np.testing.assert_array_equal(old[0].scale_,replica[0].scale_)
            for a,b in zip(old[-1].estimators_,replica[-1].estimators_):
                np.testing.assert_array_equal(a.tree_.__getstate__()['nodes'],b.tree_.__getstate__()['nodes']);np.testing.assert_array_equal(a.tree_.value,b.tree_.value)
            np.testing.assert_array_equal(old.predict_proba(X),replica.predict_proba(X));Z=np.asarray([list(r['result']['facts']['observation']['facts'].values()) for r in chosen]);modelpath=dest/f'{name}_{kind}22.joblib'
            if modelpath.exists():saved=joblib.load(modelpath);assert saved['spec_sha'] in [digest(spec),*spec.get('prior_fit_spec_digests',[])];head=saved['model']
            else:
                head=clone(old).fit(Z,y);joblib.dump(dict(model=head,features=list(M.FEATURES),spec_sha=digest(spec),train_clusters=sorted(clock_layers(bundles[name])[-1].original[0]['train_clusters'])),modelpath)
            assert head[-1].get_params()==old[-1].get_params() and head[0].get_params()==old[0].get_params();np.testing.assert_array_equal(head.classes_,old.classes_);heads[name][kind]=head;fits[name+'/'+kind]=dict(rows=len(y),columns=22,classes=Counter(map(str,y)),old_scaler_and_128_trees_exact=True,X_sha=digest(Z.tolist()),target_sha=digest(y))
        print('fits',name,flush=True)
    save(dest/'fit_verification.json',fits)
    # Branches are chosen without any scored GT cell; old C/S compatibility hooks remain protected.
    choices={}
    for arm,(useAB,useC) in ARMS.items():
        choices[arm]={}
        for key,p in points.items():
            name=profiles[key.split('/')[0]]['profile'];bundle=bundles[name];state=dict(result=type('Receipt',(),facts[key])(),old_observation=p['lk_AB15_observation']);modified=M.install_models(bundle,heads[name]['AB'] if useAB else None,heads[name]['C'] if useC else None,state);_,_,_,b8,b7,*_=clock_layers(modified);e=evaluate(p['lk_AB15_observation'],b8.AB_model,'partial15');c=evaluate_C(p['lk_AB15_observation'],b7.C_model);raw=p['raw_heads']['lk'];g=pick(e,raw);veto=should_veto({'lk':g},c);g='C' if veto else g;g='不适用' if p['grades']['dl']!='S' else g
            # Independent unchanged-model calculation must reproduce accepted LK before comparing new heads.
            _,_,_,o8,o7,*_=clock_layers(bundle);oe=evaluate(p['lk_AB15_observation'],o8.AB_model,'partial15');oc=evaluate_C(p['lk_AB15_observation'],o7.C_model);og=pick(oe,raw);og='C' if should_veto({'lk':og},oc) else og;og='不适用' if p['grades']['dl']!='S' else og;assert og==p['grades']['lk'],(key,og,p['grades']['lk'])
            choices[arm][key]=dict(AB=e,C=c,effective_LK=g,raw_hook=raw,same_LK=g==p['grades']['lk'])
        save(dest/arm/'sealed_choices.json',choices[arm])
    known=[('recipe12',points)];knownpred=[('recipe12',base)];cells=read(study/'full-visits-cells.json');summary={}
    for arm,(useAB,useC) in ARMS.items():
        folder=dest/arm;path=folder/'partial_contexts.json';reviews=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            name=profiles[key.split('/')[0]]['profile'];choice=choices[arm][key];reuse=next(((origin,rs[key]) for origin,rs in known if rs[key]['grades']['lk']==choice['effective_LK']),None)
            if reuse:r={**reuse[1],'reused_from':reuse[0]}
            else:
                r,receipt=point(market[key.split('/')[0]],p['at'],p['side'],bundles[name],heads[name]['AB'] if useAB else None,heads[name]['C'] if useC else None);assert r['grades']['lk']==choice['effective_LK'];assert receipt==facts[key];assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);r['reused_from']=None;print('point',arm,key,flush=True)
            reviews[key]=plain(r);save(path,reviews)
        save(folder/'context_receipts.json',dict(records=reviews,scope='Given-clock diagnosis; automatic clocks are not supplied by GT'))
        path=folder/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";g=reviews[key]['grades'];reuse=next(((origin,ps[n]) for origin,ps in knownpred if ps[n]['grades']==g),None);check=reuse is not None and not sentinel
            if reuse and not check:a={**reuse[1],'replayed':False,'reused_from':reuse[0]}
            else:
                name=profiles[n]['profile'];actual=M.predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[name]['AB'] if useAB else None,heads[name]['C'] if useC else None);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g);assert actual['LK_market_price22']==facts[key]
                if check:assert actual['research_horizon']==reuse[1]['group'];sentinel=True
                a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=g,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('full',arm,n,flush=True)
            pred[n]=a;save(path,pred)
        save(folder/'automatic_predictions.json',pred);s=score(meta,cells,base,pred);save(folder/'automatic_score.json',s);given=defaultdict(Counter);dims=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[]
            for c in cs:
                hit=reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'];hits.append(hit);dims[c['dim']].update(total=1,correct=hit)
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,dimensions=dims));summary[arm]=dict(automatic=s['stats'],given=given);known.append((arm,reviews));knownpred.append((arm,pred));print('score',arm,s['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[59,325,135],unscored_items=491));verify_sources(spec)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--collect-only',action='store_true');run(**vars(p.parse_args()))
