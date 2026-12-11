"""TY column policy x fixed classifier family, retaining all recipe12 gates."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .clock_cohort_coverage import clock_layers
from .clock_parent_span_benchmark import verify_sources
from .research_runtime_v12 import load
from .ty import KEEP,NAMES
from .ty_classifier import TYHead,assess,install,point,predict
from .lk_ab_market_retention import score

ARMS=('prior11_LR','legacy14_RF','prior11_RF')

def run(study,source,out):
    dest=out/'TY固定观测分级器2x2';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[59,325,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');targets={c['n']:c for c in cells if c['dim']=='ty'};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];bundles={name:load(study,name) for name in sorted({p['profile'] for p in profiles.values()})};heads={arm:{} for arm in ARMS};fits={};design={}
    for name,bundle in bundles.items():
        b4=clock_layers(bundle)[-1];old=b4.original[0]['ty'];allowed=set(b4.original[0]['train_clusters']);used=[targets[m['n']] for m in meta if m['split']=='development' and m['cluster'] in allowed and m['n'] in targets];rows=[]
        for c in used:
            p=points[f"{c['n']}/{c['at']}_{c['side']}"];assert p['input_sha']==c['input_sha'];rows.append(dict(n=c['n'],at=c['at'],side=c['side'],input_sha=c['input_sha'],cluster=by[c['n']]['cluster'],target=c['reference'],observation=p['measurements']['ty']))
        X=np.asarray([r['observation']['facts'] for r in rows]);y=[r['target'] for r in rows];replica=clone(old).fit(X,y)
        for field in ['mean_','scale_','var_']:np.testing.assert_array_equal(getattr(old[0],field),getattr(replica[0],field))
        for field in ['coef_','intercept_','classes_','n_iter_']:np.testing.assert_array_equal(getattr(old[-1],field),getattr(replica[-1],field))
        np.testing.assert_array_equal(old.predict_proba(X),replica.predict_proba(X));prior=joblib.load(out/'TY仅前置事实'/f'{name}.joblib');assert set(prior['train_clusters'])==allowed;priorhead=prior['model'];Z11=np.ascontiguousarray(X[:,KEEP]);aligned11=clone(old).fit(Z11,y);priorused=[c for c in cells if c['dim']=='ty' and by[c['n']]['split']=='development' and by[c['n']]['cluster'] in allowed];priorX=np.asarray([np.asarray(points[f"{c['n']}/{c['at']}_{c['side']}"]['measurements']['ty']['facts'])[list(KEEP)] for c in priorused]);priory=[c['reference'] for c in priorused];replica11=clone(old).fit(priorX,priory)
        for field in ['mean_','scale_','var_']:np.testing.assert_array_equal(getattr(priorhead[0],field),getattr(replica11[0],field))
        for field in ['coef_','intercept_','classes_','n_iter_']:np.testing.assert_array_equal(getattr(priorhead[-1],field),getattr(replica11[-1],field))
        np.testing.assert_array_equal(priorhead.predict_proba(priorX),replica11.predict_proba(priorX));np.testing.assert_allclose(priorhead.predict_proba(Z11),aligned11.predict_proba(Z11),rtol=0,atol=1e-12);alignedpath=dest/f'{name}_prior11_LR_aligned.joblib'
        if alignedpath.exists():
            saved=joblib.load(alignedpath);assert saved['spec_sha']==digest(spec);aligned11=saved['model']
        else:joblib.dump(dict(model=aligned11,spec_sha=digest(spec),train_clusters=sorted(allowed),policy='prior11'),alignedpath)
        heads['prior11_LR'][name]=TYHead(aligned11,'prior11');design[name]=rows;fits[name+'/LR_controls']=dict(rows=len(rows),classes=Counter(y),old14_LR_scaler_coefficients_probabilities_exact=True,old11_LR_scaler_coefficients_probabilities_exact=True,old11_source_order_exact=True,canonical11_model_aligned_to_manifest_order=True,old11_prior_order=[c['n'] for c in priorused],train_clusters=sorted(allowed))
        for policy in ['legacy14','prior11']:
            columns=list(range(14)) if policy=='legacy14' else list(KEEP);Z=np.ascontiguousarray(X[:,columns]);path=dest/f'{name}_{policy}_RF.joblib'
            if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);model=saved['model']
            else:
                model=make_pipeline(StandardScaler(),RandomForestClassifier(**spec['forest_parameters'])).fit(Z,y);joblib.dump(dict(model=model,spec_sha=digest(spec),policy=policy,train_clusters=sorted(allowed)),path)
            assert model[-1].get_params()==RandomForestClassifier(**spec['forest_parameters']).get_params();heads[policy+'_RF'][name]=TYHead(model,policy);fits[name+'/'+policy+'_RF']=dict(rows=len(rows),columns=columns,classes=Counter(y),X_sha=digest(Z.tolist()),targets_sha=digest(y),parameters=spec['forest_parameters'])
        print('fits',name,len(rows),Counter(y),flush=True)
    save(dest/'training_designs.json',design);save(dest/'fit_verification.json',fits)
    # Actual cached market facts are checked for all241 contexts; no expected TY span enters prediction.
    measured={}
    for key,p in points.items():
        n=key.split('/')[0];name=profiles[n]['profile'];old=clock_layers(bundles[name])[-1].original[0]['ty'];v=p['measurements']['ty']['facts'];assert str(old.predict([v])[0])==p['raw_heads']['ty'];assert by[int(n)]['cluster'] not in clock_layers(bundles[name])[-1].original[0]['train_clusters'];measured[key]=dict(input_sha=p['input_sha'],observation=p['measurements']['ty'],old_raw=p['raw_heads']['ty'])
    save(dest/'legacy_market_measurements.json',measured);choices={}
    for arm in ARMS:
        choices[arm]={}
        for key,p in points.items():
            name=profiles[key.split('/')[0]]['profile'];head=heads[arm][name];raw=str(head.predict([p['measurements']['ty']['facts']])[0]);effective='不适用' if p['grades']['ty']=='不适用' else raw;choices[arm][key]=dict(raw_TY=raw,effective_TY=effective,same_TY=effective==p['grades']['ty'])
        save(dest/arm/'sealed_choices.json',choices[arm])
    known=[('recipe12',points)];knownpred=[('recipe12',base)];summary={}
    for arm in ARMS:
        folder=dest/arm;path=folder/'partial_contexts.json';reviews=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            c=choices[arm][key];reuse=next(((origin,ps[key]) for origin,ps in known if ps[key]['grades']['ty']==c['effective_TY']),None)
            if reuse:r={**reuse[1],'reused_from':reuse[0]}
            else:
                n=key.split('/')[0];name=profiles[n]['profile'];r,f=point(market[n],p['at'],p['side'],bundles[name],heads[arm][name]);assert r['grades']['ty']==c['effective_TY'] and r['raw_heads']['ty']==c['raw_TY'];assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert all(r['grades'][d]==p['grades'][d] for d in ['dl','pt','lk','sf']);assert f['ty']==p['measurements']['ty'];r['reused_from']=None;print('point',arm,key,flush=True)
            reviews[key]=plain(r);save(path,reviews)
        save(folder/'context_receipts.json',dict(records=reviews,scope='Given-clock diagnostic only'))
        path=folder/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";g=reviews[key]['grades'];reuse=next(((origin,ps[n]) for origin,ps in knownpred if ps[n]['grades']==g),None);check=reuse is not None and not sentinel
            if reuse and not check:a={**reuse[1],'replayed':False,'reused_from':reuse[0]}
            else:
                name=profiles[n]['profile'];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[arm][name]);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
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
    save(dest/'summary.json',dict(arms=summary,control=[59,325,135],unscored_items=491,scope='Raw input columns and classifier family factorial; actual recipe12 prerequisites and downstream DN gates retained. Not a new launch/terminal-pattern detector.'));verify_sources(spec)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
