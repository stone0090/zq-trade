"""Only add signed optional-price availability to the completed pair17 trial."""
import argparse,hashlib,time
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .clock_measured_gate import choose
from .parent_evidence_clock_cache import CachedClockFacts
from .clock_pairwise_benchmark import stable
from .clock_pairwise_mask import training_pairs_with_mask,PairwiseMaskClockHead


def clock_score(meta,cells,old,new):
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=str(m['n']);a=new[n];b=old[n];cs=[c for c in cells if c['n']==m['n']];x=(b['bar'],b['direction']);y=(a['bar'],a['direction']);before=all(x==(c['at'],c['side']) for c in cs);after=all(y==(c['at'],c['side']) for c in cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,old_all_clocks=before,new_all_clocks=after,gain=after and not before,loss=before and not after,changed=x!=y)
        if x!=y:changes.append(dict(n=m['n'],split=m['split'],old=x,new=y,old_all_clocks=before,new_all_clocks=after))
    return dict(stats=stats,changes=changes,scope='Clock-only diagnostic; no automatic whole-case success claim.')


def run(study,source,out):
    prior=out/'定位同图成对17列排序';dest=out/'定位同图成对18列缺证方向';spec=read(dest/'fit_spec.json');spec_sha=digest(spec);sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');rows_by=read(out/'入口连续外收单特征/training_designs.json');old_designs=read(prior/'training_designs.json');old_controls=read(prior/'original_controls.json');old_manifest=read(prior/'model_manifest.json');old_fits=read(prior/'fit_verification.json');cache=CachedClockFacts.from_files(out);bundles={n:load(study,n) for n in rows_by};data={};controls={};matrices={};designs={};allowed_by={}
    for m in meta:
        n=str(m['n']);assert digest(market[n])==m['sha'];r=cache.rows[m['sha']];data[n]=(r['coords'],r['original16'],cache.enrich(market[n],r['coords'],r['original16']))
    for name,rows in rows_by.items():
        allowed=set(clock_layers(bundles[name].previous.previous)[-1].original[0]['train_clusters']);allowed_by[name]=allowed;assert old_controls[name]['all65_trees_exact'] and old_controls[name]['all_training_and15001_market_probabilities_exact'];ref=old_manifest[name];assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);assert saved['spec_sha']==digest(read(prior/'fit_spec.json')) and set(saved['train_clusters'])==allowed and saved['target']=='within_chart_pairwise_clock_preference17';old=saved['model'];assert old.n_features_in_==17 and old.n_iter_==65 and old.get_params()==clock_layers(bundles[name].previous.previous)[1].clock_head.get_params();cases=[]
        for r in rows:
            m=by[r['n']];assert m['split']=='development' and m['cluster']==r['source'] and r['source'] in allowed and r['input_sha']==m['sha'];coords,X,Z=data[str(r['n'])];assert coords==r['coords'];cases.append(dict(n=r['n'],X=Z,y=r['targets'],weights=r['weights']))
        P,y,w,ids=training_pairs_with_mask(cases);before=old_designs[name];assert [r['n'] for r in cases]==before['case_order'];assert digest(stable(P[:,:17]))==before['pair17_sha'] and digest(y.tolist())==before['pair_y_sha'] and digest(w.tolist())==before['pair_weights_sha'] and ids==before['pair_case_order'];assert np.isnan(P[:,16]).sum()==before['native_missing_pairs'];assert set(P[:,-1])<={-1.,0.,1.}
        for r in cases:np.testing.assert_allclose(w[np.asarray(ids)==r['n']].sum(),before['case_mass'][str(r['n'])],rtol=1e-12,atol=1e-12)
        controls[name]=dict(prior325_old_tree_controls_reused=True,prior_pair17_model_sha=ref['sha256'],prior_pair17_fit_reused=True,original_pair17_X_y_weights_and_order_exact=True,only_appended_signed_availability_flag=True,case_and_class_mass_exact=True,source_exclusions=True,rows=len(y),mask_nonzero=int(np.count_nonzero(P[:,-1])),native_nan_delta_retained=int(np.isnan(P[:,16]).sum()));designs[name]=dict(case_order=[r['n'] for r in cases],pair18_sha=digest(stable(P)),pair_y_sha=digest(y.tolist()),pair_weights_sha=digest(w.tolist()),train_clusters=sorted(allowed));matrices[name]=(old,P,y,w);save(dest/'prior_reconstruction_controls.json',controls);save(dest/'training_designs.json',designs)
    assert len(controls)==5;heads={};fits={};manifest={}
    for name,(old,X,y,w) in matrices.items():
        path=dest/'models'/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==spec_sha;model=saved['model']
        else:model=clone(old).fit(X,y,sample_weight=w);path.parent.mkdir(parents=True,exist_ok=True);joblib.dump(dict(model=model,spec_sha=spec_sha,train_clusters=sorted(allowed_by[name]),target='within_chart_pairwise_clock_preference18_availability',runtime_facts=17,pair_features=18,missing='native_nan_with_signed_availability'),path)
        assert model.get_params()==old.get_params() and model.n_iter_==65;heads[name]=PairwiseMaskClockHead(model);manifest[name]=dict(path=str(path),sha256=sha(path));fits[name]=dict(cases=len(designs[name]['case_order']),rows=len(y),iterations=65,parameters_exact=True,fit_seconds=time.perf_counter()-start);save(dest/'model_manifest.json',manifest);save(dest/'fit_verification.json',fits);print('clock availability fitted',name,len(y),flush=True)
    choices={}
    for m in meta:
        n=str(m['n']);name=profiles[n]['profile'];assert m['cluster'] not in allowed_by[name];coords,X,Z=data[n];old=clock_layers(bundles[name].previous.previous)[-1].original[0]['locator'].predict_proba(X);new=heads[name].predict_proba(Z);gate=choose(old,new,Z[:,-1]);prob=new if gate['apply_augmented'] else old;choices[n]=dict(source_sha=m['sha'],profile=name,bar=coords[gate['index']][0],direction=coords[gate['index']][1],gate=gate,coords=coords,scores=new[:,1].tolist(),selected_scores=prob[:,1].tolist(),score_scope='Mean antisymmetric pair18 preference from17facts and signed availability; not calibrated event probability.')
    save(dest/'sealed_market_choices.json',choices)
    ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));cells=read(study/'full-visits-cells.json');paired=read(prior/'sealed_market_choices.json');main=clock_score(meta,cells,base,choices);previous=clock_score(meta,cells,paired,choices);save(dest/'clock_diagnostic.json',dict(vs_main=main,vs_pair17=previous,actual_full_chain_required=True));verify();print('availability clock diagnostic main',main['stats'],'pair17',previous['stats'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
