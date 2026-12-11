"""Source-disjoint DL-only feature ablation, retaining complete recipe10."""
import argparse
from pathlib import Path
from dataclasses import replace
from collections import Counter,defaultdict
from unittest.mock import patch
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .dl_feature_scope import DLFeatureHead,keep,schema
from .dl_context_roles import measure as measure_roles
from .research_runtime_v10 import load,predict,VERSION
from .research_runtime_v3 import context_scope
from .lk_departure_cutoff_benchmark import layers
from .lk_ab_partial_runtime import candidate_scope as AB_scope
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .pt_retained_body import candidate_scope as body_scope
from .pt_witness_binding import candidate_scope as binding_scope
from .entry_assessment import assess
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score
from v3_entry_events import DIMS,ORDER,STAGES
from v5_ninetieth_bar import at_boundary
import v5_joint_replay as joint


def install(bundle,head):
    b9=bundle.previous;b8=b9.previous;b7=b8.previous;b5=b7.previous;b4=b5.previous
    base={**b4.original[0],'grades':{**b4.original[0]['grades'],'dl':head}}
    changed=replace(b4,original=(base,*b4.original[1:]))
    return replace(bundle,previous=replace(b9,previous=replace(b8,previous=replace(b7,previous=replace(b5,previous=changed)))))


def point(dataset,at,side,bundle):
    b8,b7,b4=layers(bundle);calls=[]
    with numeric_scope(),body_scope(),binding_scope('reaction'),AB_scope(b8.AB_model,'partial15',b7.C_model):
        original=joint.case_features
        def capture(*args,**kwargs):
            r=original(*args,**kwargs);calls.append(r);return r
        with patch.object(joint,'case_features',capture):r=assess(Context.freeze(dataset,at,side),b4)
    assert len(calls)==1
    return r,calls[0]


def guard(raw,vector,keys,probability):
    if max(vector[keys.index(k)] for k in ('v3_count','w32_count','w64_count','w96_count'))<90:return 'C'
    return 'C' if raw=='S' and probability is not None and probability>=.75 else raw


def run(study,source,out):
    dest=out/'DL直接启动量与旧评级依赖';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];bundles={name:load(study,name) for name in {r['profile'] for r in profiles.values()}};models={p:{} for p in ['no_event','no_old_grades','no_both']};changed={p:{} for p in models};fits={};training={}
    # Reconstruct the exact original cohort/order/float32 values, then prove all120 old trees.
    for name,bundle in bundles.items():
        b8,b7,b4=layers(bundle);original=b4.original[0];keys=original['features'];names=schema(keys);allowed=set(original['train_clusters']);used=sorted([c for c in cells if c['dim']=='dl' and by[c['n']]['split']=='development' and by[c['n']]['cluster'] in allowed],key=lambda c:(c['n'],f"{c['at']}_{c['side']}"));X=[];y=[];rows=[]
        for c in used:
            r=read(study/f"V5/features/{c['n']:03}.json")['entries'][f"{c['at']}_{c['side']}"];assert r['sha']==c['input_sha'];x=r['x'];v=[x['shape_'+k] for k in keys]+[(STAGES if d=='sf' else ORDER).get(x['v3_'+d+'_grade'],-1) for d in DIMS];assert len(v)==83;X.append(v);y.append(c['reference']);rows.append(dict(n=c['n'],at=c['at'],side=c['side'],input_sha=c['input_sha'],cluster=by[c['n']]['cluster'],target=c['reference']))
        X=np.asarray(X,dtype=np.float32);old=original['grades']['dl'];replica=clone(old).fit(X,y);assert len(old.estimators_)==len(replica.estimators_)==120
        for a,b in zip(old.estimators_,replica.estimators_):np.testing.assert_array_equal(a.tree_.__getstate__()['nodes'],b.tree_.__getstate__()['nodes']);np.testing.assert_array_equal(a.tree_.value,b.tree_.value)
        np.testing.assert_array_equal(old.predict_proba(X),replica.predict_proba(X));training[name]=dict(rows=rows,features=list(names),X_float32_sha=digest(X.tolist()),targets_sha=digest(y),old120_trees_exact=True)
        for policy in models:
            indices=keep(keys,policy);Z=X[:,indices];model_path=dest/policy/f'{name}.joblib';model_path.parent.mkdir(exist_ok=True)
            if model_path.exists():saved=joblib.load(model_path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=clone(old).fit(Z,y);joblib.dump(dict(model=head,train_clusters=sorted(allowed),features=[names[i] for i in indices],original_features=list(names),keep=list(indices),policy=policy,spec_sha=digest(spec)),model_path)
            assert head.get_params()==old.get_params();np.testing.assert_array_equal(head.classes_,old.classes_);models[policy][name]=head;changed[policy][name]=install(bundle,DLFeatureHead(head,keys,policy));nb8,nb7,nb4=layers(changed[policy][name]);assert nb8.AB_model is b8.AB_model and nb7.C_model is b7.C_model and changed[policy][name].clock_head is bundle.clock_head
            assert all(a is z for a,z in zip(nb4.original[1:],b4.original[1:])) and nb4.pt is b4.pt and nb4.stop is b4.stop
            assert all(nb4.original[0]['grades'][d] is original['grades'][d] for d in original['grades'] if d!='dl');assert nb4.original[0]['locator'] is original['locator'];fits[f'{name}/{policy}']=dict(rows=len(y),columns=len(indices),classes=Counter(y),train_clusters=sorted(allowed),X_sha=digest(Z.tolist()),targets_sha=digest(y),parameters_unchanged=True)
        print('fit',name,'rows',len(y),'old120trees exact',flush=True)
    save(dest/'training_designs.json',training);save(dest/'fit_verification.json',fits)
    # Collect only DL measurements, not a replay of old complete predictions.
    measurement_path=dest/'partial_context_measurements.json';measurements=read(measurement_path) if measurement_path.exists() else {}
    for key,p in points.items():
        if key in measurements:continue
        n=key.split('/')[0];bundle=bundles[profiles[n]['profile']];b8,b7,b4=layers(bundle);assert by[int(n)]['cluster'] not in b4.original[0]['train_clusters'];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha']
        with context_scope(b4):f=joint.case_features(ctx.dataset,ctx.at,ctx.side,b4.original[0]['features'])
        v=np.asarray(f['vector'],dtype=np.float32);raw=str(b4.original[0]['grades']['dl'].predict([v])[0]);assert raw==p['raw_heads']['dl'];boundary=at_boundary(ctx.dataset['bars'],ctx.side);probability=None if boundary is None else float(b4.original[1].predict_proba([boundary])[0,1]);grade=guard(raw,v,b4.original[0]['features'],probability);assert grade==p['grades']['dl']
        if p['measurements']['dl_boundary_probability'] is not None:assert probability==p['measurements']['dl_boundary_probability']
        roles=measure_roles(Context.freeze(market[n],p['at'],p['side'],p['parent']));assert [roles.facts['counts'][k] for k in ['selected_structure','balance_envelope_32','balance_envelope_64','balance_envelope_96']]==[v[b4.original[0]['features'].index(k)] for k in ['v3_count','w32_count','w64_count','w96_count']]
        measurements[key]=plain(dict(input_sha=f['sha'],vector=v.tolist(),old_raw=raw,old_grade=grade,boundary_probability=probability,roles=dict(status=roles.status,facts=roles.facts,spans=roles.spans)));save(measurement_path,measurements)
    save(dest/'context_measurements.json',measurements);summary={};known=[{k:dict(grades=p['grades'],pt_review=p['pt_review'],DL=p['grades']['dl'],origin='recipe10') for k,p in points.items()}];known_predictions=[('recipe10',base)]
    for policy in models:
        folder=dest/policy;point_path=folder/'partial_context_reviews.json';reviews=read(point_path) if point_path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            n=key.split('/')[0];name=profiles[n]['profile'];bundle=changed[policy][name];b8,b7,b4=layers(bundle);m=measurements[key];raw=str(b4.original[0]['grades']['dl'].predict([m['vector']])[0]);DL=guard(raw,m['vector'],b4.original[0]['features'],m['boundary_probability']);reused=next((group[key] for group in known if group[key]['DL']==DL),None)
            if reused:grades=reused['grades'];trace=reused['pt_review'];origin=reused['origin'];actual=None
            else:
                actual,f=point(market[n],p['at'],p['side'],bundle);assert np.array_equal(np.asarray(f['vector'],dtype=np.float32),m['vector']);assert actual['raw_heads']['dl']==raw and actual['grades']['dl']==DL;assert (actual['input_sha'],actual['parent'],actual['rear'])==(p['input_sha'],p['parent'],p['rear']);grades=actual['grades'];trace=actual['pt_review'];origin=None
            reviews[key]=plain(dict(input_sha=p['input_sha'],at=p['at'],side=p['side'],parent=p['parent'],rear=p['rear'],grades=grades,pt_review=trace,DL=DL,new_raw_DL=raw,reused_from=origin,actual_point_assessment=actual));save(point_path,reviews)
        save(folder/'context_reviews.json',reviews);save(folder/'sealed_branches.json',dict(contexts=len(reviews),new_point_assemblies=sum(r['reused_from'] is None for r in reviews.values()),scope='All branch decisions sealed before scores. Same final DL permits reuse of identical complete downstream assembly; changed DL executes actual gates.'))
        auto_path=folder/'partial_automatic_predictions.json';pred=read(auto_path) if auto_path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            old=base[key];g=reviews[f"{key}/{old['bar']}_{old['direction']}"]['grades'];same=next(((name,p[key]) for name,p in known_predictions if p[key]['grades']==g),None);check=same is not None and not sentinel
            if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                actual=predict(dict(dataset=market[key],sha256=m['sha']),changed[policy][profiles[key]['profile']]);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                r=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=g,group=actual['research_horizon'],pt_review=actual['pt_review'],replayed=True,unchanged_sentinel=check);print('full',policy,key,flush=True)
            pred[key]=r;save(auto_path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,scope='Supplied-clock diagnostic only.'));summary[policy]=dict(automatic=scores['stats'],given=given);known.append({key:{**r,'origin':policy} for key,r in reviews.items()});known_predictions.append((policy,pred));print('score',policy,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[57,323,135],scope='Only DL input column groups ablated. Parent selection, original count cap/75% boundary guard and other heads fixed. Surviving inputs still have inherited event-dependent selectors; not certified independent accumulation.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
