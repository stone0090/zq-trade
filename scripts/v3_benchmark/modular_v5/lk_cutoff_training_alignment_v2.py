"""Same source-nested LK cohorts; cross aligned training with both cutoff modes."""
import argparse
from pathlib import Path
from dataclasses import replace
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from . import lk_partial
from .research_runtime_v3 import context_scope
from .research_runtime_v10 import load,VERSION
from .lk_departure_cutoff import candidate_scope,predict
from .lk_departure_cutoff_benchmark import layers,point
from .lk_ab_partial_runtime import evaluate as evaluate_AB
from .lk_c_evidence import evaluate as evaluate_C
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def replace_heads(bundle,AB,C):
    b9=bundle.previous;b8=b9.previous;b7=b8.previous
    return replace(bundle,previous=replace(b9,previous=replace(b8,AB_model=AB,previous=replace(b7,C_model=C))))


def run(study,source,out):
    dest=out/'LK条件截断训练输入对齐2x2';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records']
    cdesign=read(out/'LK独立C训练父窗对齐/training_designs.json');abdesign=read(out/'LK当前市场AB部分观测对照/training_designs.json')['partial15'];nested={r['path']:r for r in read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json')}
    bundles={name:load(study,name) for name in cdesign};changed={};training={};fits={};selectors={};cache={}
    training_path=dest/'partial_training_observations.json';sealed=dest/'training_observations.json';observations=read(sealed) if sealed.exists() else (read(training_path) if training_path.exists() else {})
    for name,cohorts in cdesign.items():
        b=bundles[name];b8,b7,b4=layers(b);allowed=set(b4.original[0]['train_clusters']);rows=cohorts['all_market'];oldx=[];newx=[];cy=[];abx=[];aby=[];newabx=[];design=[]
        expected_ab=abdesign[name];actual_ab=[r for r in rows if r['reference_lk'] in ('A','B')];assert actual_ab==expected_ab
        for index,r in enumerate(rows):
            assert by[r['n']]['split']=='development' and by[r['n']]['cluster']==r['cluster'] and r['cluster'] in allowed
            receipt=nested[r['selector_path']];assert receipt['outer']==name and receipt['blocked']==r['cluster'] and set(receipt['train_clusters'])==allowed-{r['cluster']}
            if r['selector_path'] not in selectors:selectors[r['selector_path']]=joblib.load(r['selector_path'])['model']
            selector=selectors[r['selector_path']];inner=replace(b4,pt={**b4.pt,'selector':selector});ctx=Context.freeze(market[str(r['n'])],r['at'],r['side']);assert digest(ctx.dataset)==r['input_sha'];key=f"{name}/{index}"
            if key not in observations:
                record={}
                for mode in ['legacy','conditional']:
                    traces=[]
                    with context_scope(inner),candidate_scope(selector,mode,traces,cache):obs=lk_partial.observe(ctx.dataset,ctx.at,ctx.side)
                    assert len(traces)==1 and obs is not None
                    record[mode]=dict(observation=obs,cutoff=traces[0])
                observations[key]=plain(record);save(training_path,observations)
            record=observations[key];old=record['legacy']['observation'];new=record['conditional']['observation'];assert old==r['market_observation'];assert tuple(old['facts'])==tuple(new['facts'])==lk_partial.FEATURES
            a=list(old['facts'].values());z=list(new['facts'].values());oldx.append(a);newx.append(z);cy.append(r['target_C'])
            if r['reference_lk'] in ('A','B'):abx.append(a);newabx.append(z);aby.append(r['reference_lk'])
            design.append(dict(n=r['n'],at=r['at'],side=r['side'],cluster=r['cluster'],input_sha=r['input_sha'],selector_path=r['selector_path'],target_C=r['target_C'],reference_lk=r['reference_lk'],observation_key=key))
        heads={}
        for label,head,xx,zz,yy in [('AB',b8.AB_model,abx,newabx,aby),('C',b7.C_model,oldx,newx,cy)]:
            # Verify the old design against its fitted scaler without refitting any old head.
            scaler=head.named_steps['standardscaler'];assert scaler.n_samples_seen_==len(xx)
            np.testing.assert_allclose(scaler.mean_,np.mean(xx,axis=0),rtol=1e-12,atol=1e-12);np.testing.assert_allclose(scaler.var_,np.var(xx,axis=0),rtol=1e-12,atol=1e-12)
            path=dest/f'{name}_{label}.joblib'
            if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);h=saved['model']
            else:
                h=clone(head).fit(zz,yy);joblib.dump(dict(model=h,features=list(lk_partial.FEATURES),train_clusters=sorted(allowed),spec_sha=digest(spec),target=label,training_cutoff='conditional'),path)
            assert list(h.named_steps)==list(head.named_steps)
            for k in head.named_steps:assert h.named_steps[k].get_params()==head.named_steps[k].get_params()
            np.testing.assert_array_equal(h.classes_,head.classes_);heads[label]=h
            fits[f'{name}/{label}']=dict(rows=len(yy),changed_rows=sum(a!=z for a,z in zip(xx,zz)),classes=Counter(str(v) for v in yy),old_x_sha=digest(xx),new_x_sha=digest(zz),y_sha=digest(yy),train_clusters=sorted(allowed),same_parameters=True,old_scaler_design_verified=True)
        training[name]=design;changed[name]=replace_heads(b,heads['AB'],heads['C']);print('fit',name,{label:fits[f'{name}/{label}']['changed_rows'] for label in heads},flush=True)
    save(dest/'training_observations.json',observations);save(dest/'training_designs.json',training);save(dest/'fit_verification.json',fits)
    previous=out/'LK按同PT脱离证据条件截断';controls=read(previous/'legacy_control.json');conditional=read(previous/'context_reviews.json');known={'legacy':{},'conditional':{}}
    for key,p in points.items():known['legacy'][key]=dict(grades=p['grades'],pt_review=p['pt_review'],AB=controls[key]['AB'],C=controls[key]['C'],origin='recipe10');known['conditional'][key]=dict(grades=conditional[key]['grades'],pt_review=conditional[key]['pt_review'],AB=conditional[key]['AB'],C=conditional[key]['C'],origin='phase43')
    known_predictions=[('recipe10',base),('phase43',read(previous/'automatic_predictions.json'))];summary={};cells=read(study/'full-visits-cells.json')
    for mode in ['legacy','conditional']:
        folder=dest/('aligned_train_'+mode);path=folder/'partial_context_reviews.json';reviews=read(path) if path.exists() else {};checks=Counter()
        for key,p in points.items():
            if key in reviews:continue
            n=int(key.split('/')[0]);b=changed[profiles[str(n)]['profile']];b8,b7,b4=layers(b);source_record=controls[key] if mode=='legacy' else conditional[key];obs=source_record['observation'];AB=evaluate_AB(obs,b8.AB_model,'partial15');C=evaluate_C(obs,b7.C_model)
            # The inferred range is independent of LK heads; reuse only completed identical assembly branches.
            reused=next((r for group in known.values() for k,r in group.items() if k==key and (AB['grade'],C['confirmed_C'])==(r['AB']['grade'],r['C']['confirmed_C'])),None)
            if reused:grades=reused['grades'];trace=reused['pt_review'];actual=None;origin=reused['origin']
            else:
                actual,f,t=point(market[str(n)],p['at'],p['side'],b,mode,cache);assert f['LK_AB15_observation']==obs and f['LK_AB15_evidence']==AB and f['LK_C_evidence']==C;assert (actual['input_sha'],actual['parent'],actual['rear'])==(p['input_sha'],p['parent'],p['rear']);assert plain(t)==source_record['cutoff'];grades=actual['grades'];trace=actual['pt_review'];origin=None
            reviews[key]=plain(dict(input_sha=p['input_sha'],at=p['at'],side=p['side'],parent=p['parent'],rear=p['rear'],grades=grades,pt_review=trace,AB=AB,C=C,reused_from=origin,actual_point_assessment=actual));save(path,reviews)
        save(folder/'context_reviews.json',reviews);save(folder/'branches_sealed.json',dict(contexts=len(reviews),new_point_assemblies=sum(r['reused_from'] is None for r in reviews.values()),scope='All source-disjoint branches sealed before scoring.'))
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            old=base[key];assert m['cluster'] not in fits[f"{profiles[key]['profile']}/AB"]['train_clusters'];pk=f"{key}/{old['bar']}_{old['direction']}";g=reviews[pk]['grades'];same=next(((name,p[key]) for name,p in known_predictions if p[key]['grades']==g),None);check=same is not None and not sentinel
            if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                actual=predict(dict(dataset=market[key],sha256=m['sha']),changed[profiles[key]['profile']],mode);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                r=dict(bar=actual['bar'],direction=actual['direction'],grades=g,group=actual['research_horizon'],entry_sha=actual['entry_sha'],pt_review=actual['pt_review'],replayed=True,unchanged_sentinel=check);print('full',mode,key,flush=True)
            pred[key]=r;save(path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,scope='Given-clock diagnostic only.'));summary[mode]=dict(automatic=scores['stats'],given=given);known_predictions.append(('aligned_train_'+mode,pred))
        for key,r in reviews.items():known[mode][key]={**r,'origin':'aligned_train_'+mode}
        print('automatic',mode,scores['stats'],flush=True)
    save(dest/'summary.json',dict(new_training=summary,completed_controls=dict(old_train_legacy=[57,323,135],old_train_conditional=[56,322,134]),scope='Only source-nested LK measurement geometry changes. No validation labels fit; same cohorts, labels, order and model parameters.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['study','source','out']:p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
