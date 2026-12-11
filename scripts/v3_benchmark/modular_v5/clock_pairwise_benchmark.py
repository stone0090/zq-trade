"""Frozen17 pointwise control, then one paired-clock ranking trial."""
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
from .clock_pairwise import training_pairs,PairwiseClockHead


def stable(X):return [[None if np.isnan(v) else float(v) for v in row] for row in X]


def exact_model(a,b,X):
    assert a.get_params()==b.get_params() and a.n_iter_==b.n_iter_==65
    for field in ('classes_','_baseline_prediction'):np.testing.assert_array_equal(getattr(a,field),getattr(b,field))
    for left,right in zip(a._bin_mapper.bin_thresholds_,b._bin_mapper.bin_thresholds_):np.testing.assert_array_equal(left,right)
    assert len(a._predictors)==len(b._predictors)==65
    for left,right in zip(a._predictors,b._predictors):
        assert len(left)==len(right)==1
        for key in left[0].nodes.dtype.names:np.testing.assert_array_equal(left[0].nodes[key],right[0].nodes[key])
        for key in ('raw_left_cat_bitsets','binned_left_cat_bitsets'):np.testing.assert_array_equal(getattr(left[0],key),getattr(right[0],key))
    np.testing.assert_array_equal(a.predict_proba(X),b.predict_proba(X))


def run(study,source,out):
    dest=out/'定位同图成对17列排序';spec=read(dest/'fit_spec.json');spec_sha=digest(spec);sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');original_rows=read(out/'入口连续外收单特征/training_designs.json');original_design=read(out/'入口几何反应价距离_单位化并列/training_designs.json');cache=CachedClockFacts.from_files(out);bundles={n:load(study,n) for n in original_rows};data={};Xall=[]
    for m in meta:
        n=str(m['n']);ds=market[n];assert digest(ds)==m['sha'];r=cache.rows[m['sha']];X=r['original16'];Z=cache.enrich(ds,r['coords'],X);data[n]=(r['coords'],X,Z);Xall.extend(Z)
    Xall=np.asarray(Xall);designs={};controls={};matrices={};allowed_by_name={}
    # Complete all5 exact old controls before fitting any new preference head.
    for name,rows in original_rows.items():
        b4=clock_layers(bundles[name].previous.previous)[-1];allowed=set(b4.original[0]['train_clusters']);allowed_by_name[name]=allowed;old=clock_layers(bundles[name].previous.previous)[1].clock_head;xx=[];yy=[];ww=[];cases=[]
        for r in rows:
            m=by[r['n']];assert m['split']=='development' and m['cluster']==r['source'] and r['source'] in allowed and r['input_sha']==m['sha'];coords,X,Z=data[str(r['n'])];assert coords==r['coords'];assert sum(r['targets'])==1;xx.extend(Z);yy.extend(r['targets']);ww.extend(r['weights']);cases.append(dict(n=r['n'],X=Z,y=r['targets'],weights=r['weights']))
        X=np.asarray(xx);y=np.asarray(yy);w=np.asarray(ww);prior=original_design[name];assert [r['n'] for r in rows]==prior['original_training_order'];assert digest(stable(X))==prior['new17_sha'] and digest(y.tolist())==prior['targets_sha'] and digest(w.tolist())==prior['sample_weights_sha'];path=dest/'replicas'/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==spec_sha;replica=saved['model']
        else:replica=clone(old).fit(X,y,sample_weight=w);path.parent.mkdir(parents=True,exist_ok=True);joblib.dump(dict(model=replica,spec_sha=spec_sha,train_clusters=sorted(allowed)),path)
        exact_model(old,replica,np.r_[X,Xall]);controls[name]=dict(cases=len(rows),rows=len(y),positive=int(y.sum()),all65_trees_exact=True,binning_and_baseline_exact=True,all_training_and15001_market_probabilities_exact=True,source_exclusions=True,elapsed_seconds=time.perf_counter()-start,replica_path=str(path),replica_sha=sha(path));P,t,pw,ids=training_pairs(cases)
        for r in cases:np.testing.assert_allclose(pw[np.asarray(ids)==r['n']].sum(),sum(r['weights']),rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose([pw[t].sum(),pw[~t].sum()],[w[y].sum(),w[~y].sum()],rtol=1e-12,atol=1e-12);assert np.isfinite(P[:,:16]).all() and not np.isinf(P).any();matrices[name]=(old,P,t,pw);designs[name]=dict(case_order=[r['n'] for r in cases],original17_sha=digest(stable(X)),original_y_sha=digest(y.tolist()),original_weights_sha=digest(w.tolist()),pair17_sha=digest(stable(P)),pair_y_sha=digest(t.tolist()),pair_weights_sha=digest(pw.tolist()),pair_case_order=ids,case_mass={str(r['n']):float(sum(r['weights'])) for r in cases},native_missing_pairs=int(np.isnan(P[:,-1]).sum()),rows=len(t),total_mass=float(pw.sum()),train_clusters=sorted(allowed));save(dest/'original_controls.json',controls);save(dest/'training_designs.json',designs);print('clock original65 exact',name,len(rows),len(y),'pairrows',len(t),flush=True)
    assert len(controls)==5;heads={};fits={};manifest={}
    for name,(old,P,t,w) in matrices.items():
        path=dest/'models'/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==spec_sha;head=saved['model']
        else:head=clone(old).fit(P,t,sample_weight=w);path.parent.mkdir(parents=True,exist_ok=True);joblib.dump(dict(model=head,spec_sha=spec_sha,train_clusters=sorted(allowed_by_name[name]),target='within_chart_pairwise_clock_preference17',missing='native_nan'),path)
        assert head.get_params()==old.get_params() and head.n_iter_==65;heads[name]=PairwiseClockHead(head);fits[name]=dict(cases=len(designs[name]['case_order']),rows=len(t),iterations=head.n_iter_,parameters_exact=True,native_NaN_retained=True,fit_seconds=time.perf_counter()-start);manifest[name]=dict(path=str(path),sha256=sha(path));save(dest/'fit_verification.json',fits);save(dest/'model_manifest.json',manifest);print('clock paired fitted',name,len(t),flush=True)
    choices={}
    for m in meta:
        n=str(m['n']);name=profiles[n]['profile'];assert m['cluster'] not in allowed_by_name[name];coords,X,Z=data[n];b4=clock_layers(bundles[name].previous.previous)[-1];old=b4.original[0]['locator'].predict_proba(X);new=heads[name].predict_proba(Z);gate=choose(old,new,Z[:,-1]);prob=new if gate['apply_augmented'] else old;choices[n]=dict(source_sha=m['sha'],profile=name,bar=coords[gate['index']][0],direction=coords[gate['index']][1],gate=gate,coords=coords,scores=new[:,1].tolist(),selected_scores=prob[:,1].tolist(),score_scope='Mean antisymmetric preference; not calibrated event probability')
    save(dest/'sealed_market_choices.json',choices)
    # Score only after all model-only automatic clock decisions are sealed.
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];base=read(Path(ctl['predictions']));cells=read(study/'full-visits-cells.json');stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=str(m['n']);a=choices[n];b=base[n];cs=[c for c in cells if c['n']==m['n']];old=(b['bar'],b['direction']);new=(a['bar'],a['direction']);x=all(old==(c['at'],c['side']) for c in cs);y=all(new==(c['at'],c['side']) for c in cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,old_all_clocks=x,new_all_clocks=y,gain=y and not x,loss=x and not y,changed=old!=new,augmented_applicable=a['gate']['apply_augmented'])
        if old!=new:changes.append(dict(n=m['n'],split=m['split'],old=old,new=new,old_all_clocks=x,new_all_clocks=y,references=sorted(set((c['at'],c['side']) for c in cs))))
    save(dest/'clock_diagnostic.json',dict(stats=stats,changes=changes,actual_full_chain_required=True,scope='Clock-only diagnostic. All50 exposed validation;5 incompatible-clock cases retained. Not a whole-case accuracy claim or gate to skip real evaluation.'));verify();print('paired clock diagnostic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
