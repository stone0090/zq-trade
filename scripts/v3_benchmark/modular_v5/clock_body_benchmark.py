"""Same-cohort pointwise17→18 body fact, no old-model refitting."""
import argparse,time
from pathlib import Path
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest
from .parent_count_fit import sha
from .clock_body_sum import append
from .clock_evidence_alignment_audit import DEST
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .clock_measured_gate import choose
from .parent_evidence_clock_cache import CachedClockFacts


def stable(X):return [[None if np.isnan(v) else float(v) for v in r] for r in X]


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'fit_spec.json');spec_sha=digest(spec)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    audit=read(dest/'alignment_audit.json');assert audit['counts']['exact_closed_candidate_contexts']==15001
    design=read(out/'入口连续外收单特征/training_designs.json');old_design=read(out/'入口几何反应价距离_单位化并列/training_designs.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');cache=CachedClockFacts.from_files(out);data={}
    for m in meta:
        n=str(m['n']);ds=market[n];assert digest(ds)==m['sha'];r=cache.rows[m['sha']];X=r['original16'];Z=cache.enrich(ds,r['coords'],X);fact=read(dest/f"market_facts/{m['n']:03}.json");assert fact['market_sha']==m['sha'] and fact['coords']==r['coords'];values=[o['facts']['value'] for o in fact['observations']];A=append(Z,values);np.testing.assert_array_equal(A[:,:17],Z);data[n]=(r['coords'],X,Z,A)
    bundles={n:load(study,n) for n in design};manifest={};fits={};newdesign={};heads={};original_controls=read(out/'定位同图成对17列排序/original_controls.json')
    for name,rows in design.items():
        layers=clock_layers(bundles[name].previous.previous);old=layers[1].clock_head;allowed=set(layers[-1].original[0]['train_clusters']);X=[];A=[];y=[];w=[]
        assert original_controls[name]['all65_trees_exact'] and original_controls[name]['all_training_and15001_market_probabilities_exact']
        replica=joblib.load(original_controls[name]['replica_path'])['model'];assert sha(original_controls[name]['replica_path'])==original_controls[name]['replica_sha']
        assert old.get_params()==replica.get_params() and old.n_iter_==replica.n_iter_==65
        for left,right in zip(old._predictors,replica._predictors):np.testing.assert_array_equal(left[0].nodes,right[0].nodes)
        for row in rows:
            m=by[row['n']];assert m['split']=='development' and m['cluster']==row['source'] and m['cluster'] in allowed and row['input_sha']==m['sha']
            coords,_,Z,B=data[str(row['n'])];assert coords==row['coords'];X.extend(Z);A.extend(B);y.extend(row['targets']);w.extend(row['weights'])
        X=np.asarray(X);A=np.asarray(A);np.testing.assert_array_equal(A[:,:17],X);d=old_design[name]
        assert ([r['n'] for r in rows],digest(stable(X)),digest(y),digest(w))==(d['original_training_order'],d['new17_sha'],d['targets_sha'],d['sample_weights_sha'])
        path=dest/'models'/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==spec_sha;head=saved['model']
        else:
            start=time.perf_counter();head=clone(old).fit(A,y,sample_weight=w);saved=dict(model=head,spec_sha=spec_sha,train_clusters=sorted(allowed),target='same_original_clock_observation_pointwise18_body',fit_seconds=time.perf_counter()-start);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp');joblib.dump(saved,tmp);tmp.replace(path)
        assert head.get_params()==old.get_params() and head.n_iter_==65 and head.n_features_in_==18;np.testing.assert_array_equal(head.classes_,old.classes_)
        heads[name]=head;manifest[name]=dict(path=str(path),sha256=sha(path),train_clusters=sorted(allowed));fits[name]=dict(cases=len(rows),rows=len(y),same65_iterations_and_parameters=True,old17_values_missingness_exact=True,old325_tree_control_reused=True,fit_seconds=saved['fit_seconds']);newdesign[name]=dict(old17_sha=digest(stable(X)),new18_sha=digest(stable(A)),y_sha=digest(y),weights_sha=digest(w),case_order=[r['n'] for r in rows],train_clusters=sorted(allowed));save(dest/'fit_verification.json',fits);save(dest/'model_manifest.json',manifest);save(dest/'training_designs.json',newdesign);print('body head fit',name,len(rows),len(y),saved['fit_seconds'],flush=True)
    choices={}
    for m in meta:
        n=str(m['n']);name=profiles[n]['profile'];assert m['cluster'] not in manifest[name]['train_clusters'];coords,X,Z,A=data[n];old=clock_layers(bundles[name].previous.previous)[-1].original[0]['locator'].predict_proba(X);new=heads[name].predict_proba(A);gate=choose(old,new,Z[:,16]);prob=new if gate['apply_augmented'] else old
        choices[n]=dict(source_sha=m['sha'],profile=name,bar=coords[gate['index']][0],direction=coords[gate['index']][1],gate=gate,coords=coords,model18_scores=new[:,1].tolist(),selected_scores=prob[:,1].tolist(),schema='original17_plus_last3_signed_net_body18',scope='Model-only choices sealed before reference scoring. Original17th price-fact gate unchanged, not the new finite18th body column.')
    save(dest/'sealed_market_choices.json',choices)
    cells=read(study/'full-visits-cells.json');ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));stats={};changes=[]
    for scope in ('all','development','validation'):
        ms=[m for m in meta if scope=='all' or m['split']==scope];x=y=g=l=changed=0
        for m in ms:
            n=str(m['n']);a=choices[n];b=base[n];oldclock=(b['bar'],b['direction']);newclock=(a['bar'],a['direction']);cs=[c for c in cells if c['n']==m['n']];xo=all(oldclock==(c['at'],c['side']) for c in cs);yn=all(newclock==(c['at'],c['side']) for c in cs);x+=xo;y+=yn;g+=yn and not xo;l+=xo and not yn;changed+=oldclock!=newclock
            if scope=='all' and oldclock!=newclock:changes.append(dict(n=m['n'],split=m['split'],old=oldclock,new=newclock,old_all_clocks=xo,new_all_clocks=yn,references=sorted(set((c['at'],c['side']) for c in cs))))
        stats[scope]=dict(cases=len(ms),old_all_clocks=x,new_all_clocks=y,gain=g,loss=l,changed=changed)
    save(dest/'clock_diagnostic.json',dict(stats=stats,changes=changes,actual_full_required=True,scope='Clock-only diagnostic, never an accuracy adoption gate. Both50exposed validation and5multiple clocks retained.'))
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    print('body clock diagnostic',stats,'changes',changes,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
