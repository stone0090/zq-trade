"""PT61->59 object-quality column ablation on original frozen training rows."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .pt_grade import KEEP as PRIOR_KEEP
from .pt_object_quality import PTObjectQualityHead,KEEP,FROM61_KEEP,FromPrior61
from .pt_grade import PTPriorHead
from .pt_object_quality import point,predict
from .lk_ab_market_retention import score

ARMS=('object59',)

def run(study,source,out):
    dest=out/'PT评级去候选选择元数据';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];inputs=read(out/'PT当前数值候选训练域2x2/runtime_inputs.json');bundles={name:load(study,name) for name in {p['profile'] for p in profiles.values()}};models={}
    prior=out/'PT当前数值候选训练域2x2';designpath=out/'PT评级去直接启动特征/training_designs.json';design=read(designpath);oldproof=read(out/'PT非线性分级头/fit_verification.json');proofspec=read(out/'PT非线性分级头/spec.json');oldpinned=read(out/'research_control_pt_candidate_witness_v4.json')['fitted_models'];assert hashlib.sha256(designpath.read_bytes()).hexdigest()==proofspec['training_designs_sha256'];by={m['n']:m for m in meta};models={'object59':{}};fits={}
    for name,bundle in bundles.items():
        b4=clock_layers(bundle.previous.previous)[-1];old=b4.pt['grader'].model;oldpath=out/'PT评级去直接启动特征'/f'{name}.joblib';assert hashlib.sha256(oldpath.read_bytes()).hexdigest()==oldpinned[str(oldpath)];rows=design[name];assert oldproof[name]['exact_original_LR_reproduced'] and oldproof[name]['cases']==len(rows);allowed=set(b4.pt['train_sources']);assert all(by[r['n']]['split']=='development' and by[r['n']]['cluster'] in allowed for r in rows);X=np.asarray([r['vector'] for r in rows]);y=[r['y'] for r in rows];X61=X[:,PRIOR_KEEP];np.testing.assert_allclose(X61.mean(axis=0),old[0].mean_,rtol=1e-12,atol=1e-12);np.testing.assert_allclose(X61.var(axis=0),old[0].var_,rtol=1e-12,atol=1e-12);Z=X[:,KEEP];path=dest/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(old).fit(Z,y);joblib.dump(dict(model=head,columns=list(KEEP),dropped_selection_metadata=[43,44],train_sources=sorted(allowed),spec_sha=digest(spec),target='PT_A_vs_B'),path)
        for a,b in zip(head,old):assert a.get_params()==b.get_params()
        np.testing.assert_allclose(head[0].mean_,old[0].mean_[list(FROM61_KEEP)],rtol=1e-12,atol=1e-12);np.testing.assert_allclose(head[0].var_,old[0].var_[list(FROM61_KEEP)],rtol=1e-12,atol=1e-12);np.testing.assert_array_equal(head.classes_,old.classes_);models['object59'][name]=head;fits[name]=dict(rows=len(rows),classes=Counter(y),old_control_proof=str(out/'PT非线性分级头/fit_verification.json'),old_control_reused_after_original_matrix_and_model_hash_match=True,selected_scaler_columns_match1e12=True,columns=list(KEEP),X59_sha=digest(Z.tolist()),targets_sha=digest(y),train_sources=sorted(allowed));print('fit59',name,len(rows),flush=True)
    save(dest/'fit_verification.json',fits)
    guards=read(prior/'policy_guards.json');checks=Counter()
    for key,p in points.items():
        assert inputs[key]['input_sha']==p['input_sha'];name=profiles[key.split('/')[0]]['profile'];b4=clock_layers(bundles[name].previous.previous)[-1]
        if guards[key]['applicable']:
            oldprob=float(b4.pt['grader'].predict_proba([inputs[key]['facts']['vector']])[0,list(b4.pt['grader'].classes_).index('B')]);assert abs(oldprob-p['pt_review']['prob'])<1e-10;oldprob=p['pt_review']['prob'];g=guards[key]['branches']['B' if oldprob>.5 else 'A'];assert {**g['trace'],'prob':oldprob}==p['pt_review'];checks['original_policy_trace_reused_exact']+=1
        if inputs[key]['status']=='measured':
            head=PTObjectQualityHead(models['object59'][name]);X=np.asarray([inputs[key]['facts']['vector']]);expected=head.predict_proba(X);compat=PTPriorHead(FromPrior61(head.model));np.testing.assert_array_equal(expected,compat.predict_proba(X));checks['direct59_and_compat61_inputs_equivalent']+=1
            for mode in ['count_plus1','margin_half','metadata_missing']:
                altered=X.copy()
                if mode=='count_plus1':altered[:,43]+=1
                elif mode=='margin_half':altered[:,44]/=2
                else:altered[:,[43,44]]=np.nan
                np.testing.assert_array_equal(head.predict_proba(altered),expected);checks[mode+'_probabilities_identical']+=1
    save(dest/'invariance_and_reused_controls.json',checks);print('invariance',checks,flush=True)
    choices={}
    for arm in ARMS:
        choices[arm]={}
        for key,p in points.items():
            name=profiles[key.split('/')[0]]['profile'];g=guards[key];measurement=inputs[key];prob=None;trace=None;new=p['grades']['pt']
            if g['applicable']:
                assert measurement['status']=='measured';head=PTObjectQualityHead(models[arm][name]);prob=float(head.predict_proba([measurement['facts']['vector']])[0,list(head.classes_).index('B')]);branch=g['branches']['B' if prob>.5 else 'A'];new=branch['final_PT'];trace={**branch['trace'],'prob':prob}
            choices[arm][key]=dict(new_PT=new,probability_B=prob,trace=trace,same_PT=new==p['grades']['pt'])
        save(dest/arm/'sealed_choices.json',choices[arm])
    known=[('recipe14',points)];knownpred=[('recipe14',base)]
    for priorarm in ['legacy_expanded','current_expanded','legacy_numeric','current_numeric']:
        folder=prior/priorarm;known.append(('phase55_'+priorarm,read(folder/'context_receipts.json')['records']));knownpred.append(('phase55_'+priorarm,read(folder/'automatic_predictions.json')))
    cells=read(study/'full-visits-cells.json');summary={}
    for arm in ARMS:
        folder=dest/arm;path=folder/'partial_contexts.json';reviews=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            c=choices[arm][key];same=next(((origin,rs[key]) for origin,rs in known if rs[key]['grades']['pt']==c['new_PT']),None)
            if same:r={**same[1],'reused_from':same[0]}
            else:
                n=key.split('/')[0];name=profiles[n]['profile'];r,f=point(market[n],p['at'],p['side'],bundles[name],models[arm][name]);assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert r['grades']['pt']==c['new_PT'];assert all(r['grades'][d]==p['grades'][d] for d in ('dl','lk'));assert r['pt_review']==c['trace'];r['reused_from']=None;print('point',arm,key,flush=True)
            reviews[key]=plain(r);save(path,reviews)
        save(folder/'context_receipts.json',dict(records=reviews,scope='Supplied clocks, actual PT policy and downstream gates; not autonomous locator acceptance'))
        path=folder/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";grades=reviews[key]['grades'];same=next(((origin,ps[n]) for origin,ps in knownpred if ps[n]['grades']==grades),None);check=same is not None and not sentinel
            if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                name=profiles[n]['profile'];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],models[arm][name]);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=grades,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('full',arm,n,flush=True)
            pred[n]=a;save(path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter);dims=defaultdict(Counter)
        for m in meta:
            hits=[]
            for c in [c for c in cells if c['n']==m['n']]:
                hit=reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'];hits.append(hit);dims[c['dim']].update(total=1,correct=hit)
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,dimensions=dims));summary[arm]=dict(automatic=scores['stats'],given=given);known.append((arm,reviews));knownpred.append((arm,pred));print('score',arm,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[62,330,135],scope='Only candidate-count43 and runner-up margin44 removed; original training parent/pool and grade cohort/order/parameters, current numeric inference and all policies fixed.',unscored_items=491));verify_sources(spec)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
