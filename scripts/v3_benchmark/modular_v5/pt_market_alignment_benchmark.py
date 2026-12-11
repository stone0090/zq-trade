"""Assemble four PT training-domain arms with unchanged recipe14 market inputs."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib
from .audit import read,save
from .contracts import Context
from .facts import plain
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .pt_grade import PTPriorHead
from .pt_training_runtime import policy_branch,point,predict
from .lk_ab_market_retention import score

ARMS=('legacy_expanded','current_expanded','legacy_numeric','current_numeric')

def run(study,source,out):
    dest=out/'PT当前数值候选训练域2x2';spec=read(dest/'evaluation_spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];inputs=read(dest/'runtime_inputs.json');bundles={name:load(study,name) for name in {p['profile'] for p in profiles.values()}};models={}
    for arm in ARMS:
        models[arm]={}
        for name in bundles:
            path=out/'PT训练输入生产者2x2'/arm/f'{name}.joblib' if arm.endswith('expanded') else dest/f'{name}_{arm}.joblib';models[arm][name]=joblib.load(path)['model']
    path=dest/'partial_policy_guards.json';guards=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in guards:continue
        if p['side']!='long' or p['grades']['pt'] not in ('A','B') or 'prob' not in p['pt_review']:
            guards[key]=dict(applicable=False,reason='unchanged_short_non_AB_or_missing_actual_PT_input');save(path,guards);continue
        n=key.split('/')[0];bundle=bundles[profiles[n]['profile']];ctx=Context.freeze(market[n],p['at'],p['side']);branches={c:policy_branch(ctx,bundle,p,c) for c in ('A','B')};oldprob=p['pt_review']['prob'];selected=branches['B' if oldprob>.5 else 'A'];oldtrace={**selected['trace'],'prob':oldprob};assert oldtrace==p['pt_review'],(key,oldtrace,p['pt_review']);assert selected['final_PT']==p['grades']['pt'];guards[key]=dict(applicable=True,branches=branches,original_policy_trace_exact=True);save(path,guards)
        if len(guards)%40==0:print('policy guards',len(guards),flush=True)
    save(dest/'policy_guards.json',guards);print('guard control exact',sum(g['applicable'] for g in guards.values()),flush=True)
    choices={}
    for arm in ARMS:
        choices[arm]={}
        for key,p in points.items():
            name=profiles[key.split('/')[0]]['profile'];g=guards[key];measurement=inputs[key];prob=None;trace=None;new=p['grades']['pt']
            if g['applicable']:
                assert measurement['status']=='measured';head=PTPriorHead(models[arm][name]);prob=float(head.predict_proba([measurement['facts']['vector']])[0,list(head.classes_).index('B')]);branch=g['branches']['B' if prob>.5 else 'A'];new=branch['final_PT'];trace={**branch['trace'],'prob':prob}
            choices[arm][key]=dict(new_PT=new,probability_B=prob,trace=trace,same_PT=new==p['grades']['pt'])
        save(dest/arm/'sealed_choices.json',choices[arm])
    known=[('recipe14',points)];knownpred=[('recipe14',base)];cells=read(study/'full-visits-cells.json');summary={}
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
    save(dest/'summary.json',dict(arms=summary,control=[62,330,135],scope='Training parent and candidate-pool factorial at fixed current numeric inference; original grade cohort and all model settings fixed.',unscored_items=491));verify_sources(spec)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
