"""Cross the same-cohort LK training and inference ranges without other changes."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from unittest.mock import patch
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .lk_partial import FEATURES
from .lk_posthead_extent import alter,candidate_scope,LATE
from .lk_departure_cutoff_benchmark import layers
from .lk_cutoff_training_alignment_v2 import replace_heads
from .lk_ab_partial_runtime import candidate_scope as AB_scope,evaluate as evaluate_AB
from .lk_c_evidence import evaluate as evaluate_C
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .pt_retained_body import candidate_scope as body_scope
from .pt_witness_binding import candidate_scope as binding_scope
from .research_runtime_v10 import load,predict,VERSION
from .entry_assessment import assess
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score
import v5_joint_replay as joint


def point(ds,at,side,bundle,mode):
    b8,b7,b4=layers(bundle);calls=[]
    with numeric_scope(),body_scope(),binding_scope('reaction'),AB_scope(b8.AB_model,'partial15',b7.C_model),candidate_scope(mode):
        original=joint.case_features
        def captured(*args,**kwargs):
            r=original(*args,**kwargs);calls.append(r);return r
        with patch.object(joint,'case_features',captured):r=assess(Context.freeze(ds,at,side),b4)
    assert len(calls)==1
    return r,calls[0]


def run(study,source,out):
    dest=out/'LK头后完整范围单因素';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];facts=read(dest/'market_extent_facts.json')
    cdesign=read(out/'LK独立C训练父窗对齐/training_designs.json');abdesign=read(out/'LK当前市场AB部分观测对照/training_designs.json')['partial15'];nested={r['path']:r for r in read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json')};bundles={n:load(study,n) for n in cdesign};aligned={};training={};fits={}
    # All ten models use the exact original source-nested development cohorts.
    for name,cohorts in cdesign.items():
        b=bundles[name];b8,b7,b4=layers(b);allowed=set(b4.original[0]['train_clusters']);rows=cohorts['all_market'];observations=[]
        assert [r for r in rows if r['reference_lk'] in ('A','B')]==abdesign[name]
        for r in rows:
            assert by[r['n']]['split']=='development' and r['cluster'] in allowed and by[r['n']]['cluster']==r['cluster'];receipt=nested[r['selector_path']];assert receipt['outer']==name and receipt['blocked']==r['cluster'] and set(receipt['train_clusters'])==allowed-{r['cluster']}
            ctx=Context.freeze(market[str(r['n'])],r['at'],r['side']);assert digest(ctx.dataset)==r['input_sha'];old=r['market_observation'];new=alter(old,ctx.dataset['bars'],r['side'],'posthead');assert tuple(old['facts'])==tuple(new['facts'])==FEATURES
            assert all(old['facts'][k]==new['facts'][k] for k in FEATURES if k not in LATE)
            observations.append(dict(n=r['n'],at=r['at'],side=r['side'],cluster=r['cluster'],input_sha=r['input_sha'],selector_path=r['selector_path'],reference_lk=r['reference_lk'],target_C=r['target_C'],old_observation=old,new_observation=new))
        training[name]=observations;heads={}
        for label,old_head in [('AB',b8.AB_model),('C',b7.C_model)]:
            selected=[r for r in observations if label=='C' or r['reference_lk'] in ('A','B')];xx=[list(r['old_observation']['facts'].values()) for r in selected];zz=[list(r['new_observation']['facts'].values()) for r in selected];yy=[r['reference_lk'] if label=='AB' else r['target_C'] for r in selected]
            assert old_head[0].n_samples_seen_==len(yy);np.testing.assert_allclose(old_head[0].mean_,np.mean(xx,axis=0),rtol=1e-12,atol=1e-12);np.testing.assert_allclose(old_head[0].var_,np.var(xx,axis=0),rtol=1e-12,atol=1e-12)
            model_path=dest/f'{name}_{label}.joblib'
            if model_path.exists():saved=joblib.load(model_path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=clone(old_head).fit(zz,yy);joblib.dump(dict(model=head,features=list(FEATURES),train_clusters=sorted(allowed),target=label,spec_sha=digest(spec),training_extent='whole_posthead_not_certified_shoulder'),model_path)
            for step in head.named_steps:assert head.named_steps[step].get_params()==old_head.named_steps[step].get_params()
            np.testing.assert_array_equal(head.classes_,old_head.classes_);heads[label]=head
            fits[f'{name}/{label}']=dict(rows=len(yy),changed_rows=sum(a!=z for a,z in zip(xx,zz)),old_x_sha=digest(xx),new_x_sha=digest(zz),targets_sha=digest(yy),train_clusters=sorted(allowed),parameters_unchanged=True)
        aligned[name]=replace_heads(b,heads['AB'],heads['C']);print('fit',name,{k:fits[f'{name}/{k}']['changed_rows'] for k in heads},flush=True)
    save(dest/'training_designs.json',training);save(dest/'fit_verification.json',fits)
    # Verify old head probabilities against pinned receipts, no completed replay.
    controls={}
    for key,p in points.items():
        n=key.split('/')[0];b8,b7,b4=layers(bundles[profiles[n]['profile']]);assert by[int(n)]['cluster'] not in b4.original[0]['train_clusters'];obs=p['lk_AB15_observation'];AB=evaluate_AB(obs,b8.AB_model,'partial15');C=evaluate_C(obs,b7.C_model);assert all(v==p['lk_AB15_evidence'][k] for k,v in AB.items()) and all(v==p['lk_C_evidence'][k] for k,v in C.items());controls[key]=dict(grades=p['grades'],pt_review=p['pt_review'],AB=AB,C=C,origin='recipe10')
    save(dest/'legacy_probabilities_verified.json',dict(contexts=len(controls),scope='Previously completed measurements pinned; old heads probabilities exactly recomputed, no old fit.'))
    known=[controls];known_predictions=[('recipe10',base)];summary={}
    for arm,model_set,mode in [('old_train_posthead',bundles,'posthead'),('aligned_train_legacy32',aligned,'legacy32'),('aligned_train_posthead',aligned,'posthead')]:
        folder=dest/arm;point_cache=folder/'partial_context_reviews.json';reviews=read(point_cache) if point_cache.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            n=key.split('/')[0];bundle=model_set[profiles[n]['profile']];b8,b7,b4=layers(bundle);obs=p['lk_AB15_observation'] if mode=='legacy32' else facts[key].get('new_observation');AB=evaluate_AB(obs,b8.AB_model,'partial15');C=evaluate_C(obs,b7.C_model)
            reused=next((group[key] for group in known if (AB['grade'],C['confirmed_C'])==(group[key]['AB']['grade'],group[key]['C']['confirmed_C'])),None)
            if reused:grades=reused['grades'];trace=reused['pt_review'];origin=reused['origin'];actual=None
            else:
                actual,f=point(market[n],p['at'],p['side'],bundle,mode);assert f['LK_AB15_observation']==obs and f['LK_AB15_evidence']==AB and f['LK_C_evidence']==C;assert (actual['input_sha'],actual['parent'],actual['rear'])==(p['input_sha'],p['parent'],p['rear']);grades=actual['grades'];trace=actual['pt_review'];origin=None
            reviews[key]=plain(dict(input_sha=p['input_sha'],at=p['at'],side=p['side'],parent=p['parent'],rear=p['rear'],grades=grades,pt_review=trace,AB=AB,C=C,reused_from=origin,actual_point_assessment=actual));save(point_cache,reviews)
        save(folder/'context_reviews.json',reviews);save(folder/'sealed_branches.json',dict(contexts=len(reviews),new_point_assemblies=sum(r['reused_from'] is None for r in reviews.values()),scope='All frozen-source-disjoint branches sealed before score.'))
        automatic_cache=folder/'partial_automatic_predictions.json';pred=read(automatic_cache) if automatic_cache.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            old=base[key];g=reviews[f"{key}/{old['bar']}_{old['direction']}"]['grades'];same=next(((name,p[key]) for name,p in known_predictions if p[key]['grades']==g),None);check=same is not None and not sentinel
            if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                with candidate_scope(mode):actual=predict(dict(dataset=market[key],sha256=m['sha']),model_set[profiles[key]['profile']])
                assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                r=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=g,group=actual['research_horizon'],pt_review=actual['pt_review'],replayed=True,unchanged_sentinel=check);print('full',arm,key,flush=True)
            pred[key]=r;save(automatic_cache,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,scope='Supplied reference clock diagnostic only.'));summary[arm]=dict(automatic=scores['stats'],given=given);known.append({key:{**r,'origin':arm} for key,r in reviews.items()});known_predictions.append((arm,pred));print('score',arm,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,completed_control=[57,323,135],scope='Only four late-distribution measurement extents change. No certified shoulder claim, parent/cutoff/local facts/parameters fixed, no validation fit.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
