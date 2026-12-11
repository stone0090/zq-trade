"""One added factual scalar, placed in AB/C heads independently (2x2)."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,ModuleResult
from .facts import plain
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .lk_head_center_shift import FEATURES,OLD
from .lk_center_runtime import Bound16Head,point,predict
from .lk_ab_partial_runtime import evaluate as evaluate_AB,pick
from .lk_c_evidence import evaluate as evaluate_C,should_veto
from .lk_ab_market_retention import score

ARMS={'AB16_C15':(True,False),'AB15_C16':(False,True),'AB16_C16':(True,True)}


def run(study,source,out):
    dest=out/'LK头前后中心分级2x2';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    prepared=out/'LK头前后中心单事实';training=read(prepared/'training_observations.json');runtime=read(prepared/'runtime_observations.json');oldproof=read(out/'LK十五事实联合分级/fit_verification.json');oldABdesign=read(out/'LK当前市场AB部分观测对照/training_designs.json')['partial15'];cohorts=read(out/'LK独立C训练父窗对齐/training_designs.json');nested=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json');inner={r['path']:r for r in nested}
    for r in nested:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'] and r['blocked'] not in r['train_clusters']
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];bundles={name:load(study,name) for name in training};heads={};fits={}
    for name,rows in training.items():
        _,_,_,b8,b7,*rest=clock_layers(bundles[name].previous.previous);allowed=set(rest[-1].original[0]['train_clusters']);heads[name]={}
        assert [(r['n'],r['at'],r['side']) for r in rows]==[(r['n'],r['at'],r['side']) for r in cohorts[name]['all_market']]
        for r in rows:
            assert by[r['n']]['split']=='development' and r['cluster'] in allowed and r['result']['status']=='measured';receipt=inner[r['selector_path']];assert receipt['outer']==name and receipt['blocked']==r['cluster'] and set(receipt['train_clusters'])==allowed-{r['cluster']}
        for kind,old in [('AB',b8.AB_model),('C',b7.C_model)]:
            selected=[r for r in rows if kind=='C' or r['reference_lk'] in ('A','B')]
            if kind=='AB':assert [(r['n'],r['at'],r['side'],r['input_sha']) for r in selected]==[(r['n'],r['at'],r['side'],r['input_sha']) for r in oldABdesign[name]]
            values=[r['result']['facts']['observation']['facts'] for r in selected];assert all(tuple(v)==FEATURES for v in values);X=np.asarray([[v[k] for k in OLD] for v in values]);Z=np.asarray([list(v.values()) for v in values]);y=[r['target_C'] if kind=='C' else r['reference_lk'] for r in selected]
            if kind=='C':
                assert oldproof[name]['binary_C_128_trees_scaler_and_probabilities_exact'] and digest(X.tolist())==oldproof[name]['X_sha'] and digest(y)==oldproof[name]['binary_targets_sha'];control='completed_binary_C_control_reused_after_matrix_target_identity'
            else:
                replica=clone(old).fit(X,y)
                for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(old[0],f),getattr(replica[0],f))
                for a,b in zip(old[-1].estimators_,replica[-1].estimators_):np.testing.assert_array_equal(a.tree_.__getstate__()['nodes'],b.tree_.__getstate__()['nodes']);np.testing.assert_array_equal(a.tree_.value,b.tree_.value)
                np.testing.assert_array_equal(old.predict_proba(X),replica.predict_proba(X));control='original_AB_128trees_scaler_probabilities_exact'
            path=dest/f'{name}_{kind}16.joblib'
            if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);model=saved['model']
            else:
                model=clone(old).fit(Z,y);joblib.dump(dict(model=model,features=list(FEATURES),spec_sha=digest(spec),target=kind,train_clusters=sorted(allowed)),path)
            for a,b in zip(model,old):assert a.get_params()==b.get_params()
            np.testing.assert_array_equal(model.classes_,old.classes_)
            for f in ('mean_','var_','scale_'):np.testing.assert_allclose(getattr(model[0],f)[:15],getattr(old[0],f),rtol=1e-12,atol=1e-12)
            heads[name][kind]=model;fits[name+'/'+kind]=dict(rows=len(y),columns=16,classes=Counter(map(str,y)),old_control=control,X15_sha=digest(X.tolist()),X16_sha=digest(Z.tolist()),targets_sha=digest(y),original_parameters_unchanged=True,first15_scaler_columns_match1e12=True);print('fit center',name,kind,len(y),flush=True)
    save(dest/'fit_verification.json',fits)
    prior_choices=read(out/'LK十五事实联合分级/sealed_choices.json');choices={};checks=Counter()
    for arm,(useAB,useC) in ARMS.items():
        choices[arm]={}
        for key,p in points.items():
            n=key.split('/')[0];name=profiles[n]['profile'];_,_,_,b8,b7,*_=clock_layers(bundles[name].previous.previous);m=runtime[key];ctx=Context.freeze(market[n],p['at'],p['side']);assert ctx.key==m['context_key'] and digest(ctx.dataset)==p['input_sha'];state=dict(result=ModuleResult(**m),old_observation=p['lk_AB15_observation'],context_key=ctx.key);assert prior_choices[key]['input_sha']==p['input_sha']
            AB=Bound16Head(heads[name]['AB'],b8.AB_model,state) if useAB else b8.AB_model;C=Bound16Head(heads[name]['C'],b7.C_model,state) if useC else b7.C_model
            e=evaluate_AB(p['lk_AB15_observation'],AB,'partial15');c=evaluate_C(p['lk_AB15_observation'],C);raw=p['raw_heads']['lk'];old=pick(prior_choices[key]['AB'],raw);old='C' if should_veto({'lk':old},prior_choices[key]['C']) else old;old='不适用' if p['grades']['dl']!='S' else old;assert old==p['grades']['lk'];checks['old_split_LK_exact']+=1
            new=pick(e,raw);new='C' if should_veto({'lk':new},c) else new;new='不适用' if p['grades']['dl']!='S' else new
            choices[arm][key]=dict(new_LK=new,same_LK=new==old,AB=e,C=c,measurement=m)
        save(dest/arm/'sealed_choices.json',choices[arm]);print('center changes',arm,sum(not x['same_LK'] for x in choices[arm].values()),flush=True)
    save(dest/'split_controls.json',checks)
    controls=[]
    for n in (52,54,136):
        a=base[str(n)];name=profiles[str(n)]['profile'];p=points[f"{n}/{a['bar']}_{a['direction']}"];r,f=point(market[str(n)],a['bar'],a['direction'],bundles[name]);assert (r['input_sha'],r['parent'],r['rear'],r['grades'],r['pt_review'])==(p['input_sha'],p['parent'],p['rear'],p['grades'],p['pt_review']);assert r['lk_center_shift_measurement']==runtime[f"{n}/{a['bar']}_{a['direction']}"];controls.append(n)
    m=by[52];name=profiles['52']['profile'];actual=predict(dict(dataset=market['52'],sha256=m['sha']),bundles[name]);assert (actual['bar'],actual['direction'],actual['grades'],actual['research_horizon'])==(base['52']['bar'],base['52']['direction'],base['52']['grades'],base['52']['group']);save(dest/'actual_old_controls.json',dict(points=controls,full=52,disabled_new_heads_exact=True))
    known=[('recipe14',points)];knownpred=[('recipe14',base)];summary={}
    for arm,(useAB,useC) in ARMS.items():
        folder=dest/arm;path=folder/'partial_contexts.json';reviews=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            choice=choices[arm][key];name=profiles[key.split('/')[0]]['profile'];same=next(((origin,rs[key]) for origin,rs in known if rs[key]['grades']['lk']==choice['new_LK']),None)
            if same:r={**same[1],'reused_from':same[0]}
            else:
                r,f=point(market[key.split('/')[0]],p['at'],p['side'],bundles[name],heads[name]['AB'] if useAB else None,heads[name]['C'] if useC else None);assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert r['grades']['dl']==p['grades']['dl'] and r['grades']['lk']==choice['new_LK'];assert plain(r['lk_AB15_observation'])==p['lk_AB15_observation'];assert r['lk_center_shift_measurement']==runtime[key]
                for field in ('PT_object_v9','measurement_roles','DL_bridge_qualification'):
                    if field in p:r[field]=p[field]
                r['reused_from']=None;print('point center',arm,key,p['grades']['lk'],'->',r['grades']['lk'],flush=True)
            historical={k:r.pop(k) for k in ('lk_AB15_hook','lk_AB15_candidate','lk_candidate','initial_assembly','pre_pt') if k in r};r['previous_intermediate_receipt']=dict(origin=r['reused_from'],fields=historical,scope='Historical intermediate fields, not current observations') if r['reused_from'] else dict(origin='actual_point',fields=historical,scope='Actual replayed intermediate fields')
            r['lk_AB15_evidence']=choice['AB'];r['lk_C_evidence']=choice['C'];r['lk_center_shift_measurement']=choice['measurement'];r['lk_input_roles']=dict(arm=arm,AB_columns=16 if useAB else 15,C_columns=16 if useC else 15,availability_policy='partial15',scope='Same old15 compatibility observation; Bound16 routes only current measured extra scalar. Raw compatibility C/S protection unchanged.')
            reviews[key]=plain(r);save(path,reviews)
        save(folder/'context_receipts.json',dict(records=reviews,scope='Same current market context and parent; actual fixed split scoring and prerequisites. Identical LK final branch reuses complete downstream grades.'))
        path=folder/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            old=base[n];g=reviews[f"{n}/{old['bar']}_{old['direction']}"]['grades'];same=next(((origin,ps[n]) for origin,ps in knownpred if ps[n]['grades']==g),None);check=same is not None and not sentinel
            if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                name=profiles[n]['profile'];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[name]['AB'] if useAB else None,heads[name]['C'] if useC else None);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=g,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('full center',arm,n,flush=True)
            a['LK_feature_arm']=arm;pred[n]=a;save(path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter)
        for m in meta:
            hits=[reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cells if c['n']==m['n']]
            for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given));summary[arm]=dict(automatic=scores['stats'],given=given);known.append((arm,reviews));knownpred.append((arm,pred));print('center score',arm,scores['stats'],flush=True)
    save(dest/'summary.json',dict(control=[62,330,135],arms=summary,unscored_items=491,scope='One factual scalar by split-head placement; rejected joint-letter heads excluded.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
