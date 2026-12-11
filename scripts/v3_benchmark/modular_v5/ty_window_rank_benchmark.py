"""Fixed twelve-candidate ranking x matched source-nested TY grading."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from .audit import read,save
from .contracts import digest
from .facts import plain
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v13 import load
from .ty import NAMES
from .ty_classifier import TYHead
from .ty_window_rank import WindowRanker,select,point,predict
from .lk_ab_market_retention import score

ARMS={'selector_only':(True,False),'head_only':(False,True),'selector_and_head':(True,True)}

def run(study,source,out):
    dest=out/'TY十二候选前置排序2x2';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[59,327,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');points=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']));frames=read(out/'TY十二候选范围核验/market_frames.json');design=read(out/'TY固定观测分级器2x2/training_designs.json');refs=[r for r in read(out/'onset_reference_ledger.json')['rows'] if r['status']=='explicit_first_launch' and r['split']=='development'];bundles={name:load(study,name) for name in design};models={};fits={};trainrows={};rankreceipts=[]
    for r in refs:
        assert digest(read(Path(r['source'])))==r['annotation_sha'];key=f"{r['n']}/{r['at']}_{r['side']}";assert frames[key]['input_sha']==r['input_sha'];assert frames[key]['frame']['launch']==r['launch'];assert any(v['span']==r['ty'] for v in frames[key]['frame']['candidates'])
    def fitted_ranker(name,allowed,blocked=None):
        tag=name+('-outer' if blocked is None else '-without-'+blocked[:16]);path=dest/f'{tag}.joblib';rows=[];X=[];y=[];weights=[];seen=set()
        for r in sorted(refs,key=lambda r:r['n']):
            if r['cluster'] not in allowed:continue
            identity=(r['input_sha'],r['side'],tuple(r['ty']))
            if identity in seen:continue
            seen.add(identity);f=frames[f"{r['n']}/{r['at']}_{r['side']}"]['frame'];hits=[c['span']==r['ty'] for c in f['candidates']];assert sum(hits)==1
            for c,hit in zip(f['candidates'],hits):X.append([c['prior_facts'][k] for k in NAMES]);y.append(bool(hit));weights.append(.5 if hit else .5/(len(hits)-1))
            rows.append(dict(n=r['n'],cluster=r['cluster'],input_sha=r['input_sha'],range=r['ty'],at=r['at'],side=r['side']))
        assert rows,'No source-disjoint coordinate evidence';X=np.asarray(X);y=np.asarray(y,dtype=bool)
        if path.exists():saved=joblib.load(path);assert saved['spec_sha'] in [digest(spec),*spec.get('prior_model_spec_digests',[])] and saved['blocked']==blocked;model=saved['model']
        else:
            model=make_pipeline(StandardScaler(),LogisticRegression(**spec['selector_parameters'])).fit(X,y,logisticregression__sample_weight=weights);joblib.dump(dict(model=model,spec_sha=digest(spec),train_clusters=sorted(allowed),blocked=blocked,rows=rows,features=list(NAMES),role='boolean_exact_coordinate_ranker_not_grade_or_maturity'),path)
        assert model[-1].get_params()==LogisticRegression(**spec['selector_parameters']).get_params();receipt=dict(profile=name,blocked=blocked,rows=rows,cases=len(rows),candidate_rows=len(y),train_clusters=sorted(allowed),path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),X_sha=digest(X.tolist()),targets_sha=digest(y.tolist()),weights_sha=digest(weights));rankreceipts.append(receipt);return WindowRanker(model),receipt
    for name,rows in design.items():
        bundle=bundles[name];allowed=set(clock_layers(bundle.previous)[-1].original[0]['train_clusters']);outer,receipt=fitted_ranker(name,allowed);inner={};selected=[];X=[];y=[]
        for row in rows:
            n=row['n'];cluster=by[n]['cluster'];assert by[n]['split']=='development' and cluster in allowed;key=f"{n}/{row['at']}_{row['side']}";f=frames[key]['frame'];assert frames[key]['input_sha']==row['input_sha']
            if cluster not in inner:inner[cluster]=fitted_ranker(name,allowed-{cluster},cluster)
            ranker,r=inner[cluster];assert cluster not in r['train_clusters'];observed,choice=select(f,ranker);X.append([observed['facts'][i] for i in TYHead(bundle.TY_model,'prior11').columns]);y.append(row['target']);selected.append({**row,'selected_observation':observed,'selector_receipt':r['path'],'selection':choice})
        # Current canonical11 LR proof/cohort/order is frozen; only its input observations change.
        assert [(r['n'],r['at'],r['side'],r['target']) for r in selected]==[(r['n'],r['at'],r['side'],r['target']) for r in rows];X=np.asarray(X);path=dest/f'{name}-matched-grade.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha'] in [digest(spec),*spec.get('prior_model_spec_digests',[])];model=saved['model']
        else:
            model=clone(bundle.TY_model).fit(X,y);joblib.dump(dict(model=model,spec_sha=digest(spec),train_clusters=sorted(allowed),features=list(NAMES),target='TY_letter',source_nested=True),path)
        for a,b in zip(model,bundle.TY_model):assert a.get_params()==b.get_params()
        np.testing.assert_array_equal(model.classes_,bundle.TY_model.classes_);models[name]=dict(ranker=outer,head=model);trainrows[name]=selected;fits[name]=dict(rows=len(rows),classes=Counter(y),outer_coordinate_cases=receipt['cases'],inner_coordinate_cases={k:v[1]['cases'] for k,v in inner.items()},changed_training_span=sum(r['observation']['span']!=r['selected_observation']['span'] for r in selected),X_sha=digest(X.tolist()),targets_sha=digest(y),train_clusters=sorted(allowed));print('fits',name,fits[name]['outer_coordinate_cases'],'coordinate /',len(rows),'grade',flush=True)
    save(dest/'ranker_training_receipts.json',rankreceipts);save(dest/'training_designs.json',trainrows);save(dest/'fit_verification.json',fits)
    choices={};coordinate={}
    for arm,(use_rank,use_head) in ARMS.items():
        choices[arm]={}
        for key,p in points.items():
            name=profiles[key.split('/')[0]]['profile'];f=frames[key]['frame'];observation,selection=select(f,models[name]['ranker'] if use_rank else None);head=TYHead(models[name]['head'] if use_head else bundles[name].TY_model,'prior11');raw=str(head.predict([observation['facts']])[0]);effective='不适用' if p['grades']['ty']=='不适用' else raw;choices[arm][key]=dict(raw_TY=raw,effective_TY=effective,same_TY=effective==p['grades']['ty'],observation=observation,selection=selection)
        save(dest/arm/'sealed_choices.json',choices[arm])
    # Full prior assemblies differ only in TY classification; their actual DN gates may be reused.
    known=[('recipe13',points)];knownpred=[('recipe13',base)];oldctl=read(out/'preserved_controls/recipe12_before_phase53.json');known.append(('recipe12',read(Path(oldctl['context_receipts']))['records']));knownpred.append(('recipe12',read(Path(oldctl['predictions']))))
    for arm in ['legacy14_RF','prior11_RF']:
        folder=out/'TY固定观测分级器2x2'/arm;known.append(('phase53_'+arm,read(folder/'context_receipts.json')['records']));knownpred.append(('phase53_'+arm,read(folder/'automatic_predictions.json')))
    cells=read(study/'full-visits-cells.json');summary={}
    for arm,(use_rank,use_head) in ARMS.items():
        folder=dest/arm;path=folder/'partial_contexts.json';reviews=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            c=choices[arm][key];same=next(((origin,ps[key]) for origin,ps in known if ps[key]['grades']['ty']==c['effective_TY']),None)
            if same:r={**same[1],'reused_from':same[0]}
            else:
                n=key.split('/')[0];name=profiles[n]['profile'];r,f,receipt=point(market[n],p['at'],p['side'],bundles[name],models[name]['ranker'] if use_rank else None,models[name]['head'] if use_head else None);assert r['grades']['ty']==c['effective_TY'] and r['raw_heads']['ty']==c['raw_TY'];assert f['ty']==c['observation'];assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert all(r['grades'][k]==p['grades'][k] for k in ['dl','pt','lk','sf']);assert all(receipt[k]==c['selection'][k] for k in c['selection']);r['reused_from']=None;print('point',arm,key,flush=True)
            reviews[key]=plain(r);save(path,reviews)
        save(folder/'context_receipts.json',dict(records=reviews,scope='Supplied clock diagnosis, not autonomous acceptance'))
        path=folder/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";g=reviews[key]['grades'];same=next(((origin,ps[n]) for origin,ps in knownpred if ps[n]['grades']==g),None);check=same is not None and (not sentinel or m['n'] in (3,182))
            if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                name=profiles[n]['profile'];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],models[name]['ranker'] if use_rank else None,models[name]['head'] if use_head else None);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g);assert all(actual['TY_window_rank'][k]==choices[arm][key]['selection'][k] for k in choices[arm][key]['selection'])
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=g,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('full',arm,n,flush=True)
            pred[n]=a;save(path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter);dims=defaultdict(Counter)
        for m in meta:
            hits=[]
            for c in [c for c in cells if c['n']==m['n']]:
                hit=reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'];hits.append(hit);dims[c['dim']].update(total=1,correct=hit)
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,dimensions=dims));summary[arm]=dict(automatic=scores['stats'],given=given);known.append((arm,reviews));knownpred.append((arm,pred));print('score',arm,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[59,327,135],unscored_items=491));verify_sources(spec)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
