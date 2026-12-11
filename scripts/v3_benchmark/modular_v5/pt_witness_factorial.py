"""Frozen witness band x retained-close tolerance2x2; no model/parent changes."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime_v3 import load,context_scope
from .pt_retained_witness import evidence
from .retained_trial_runtime import predict
import v5_joint_replay as joint


def score(meta,cells,base,pred):
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a.get('replayed',False))
        if (a['grades'],a['group'])!=(b['grades'],b['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    return dict(stats=stats,changes=changes)


def run(study,source,out):
    dest=out/'PT保护价带与留回2x2';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-parent-pt-context-v3'
    base=read(Path(control['predictions']));meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})};raw_cache={};control_cache={};reproduced=[]
    legacy_trace=read(out/'PT同带影线留回证据/decision_trace.json')
    for m in meta:
        n=m['n'];b=base[str(n)]
        if b['direction']!='long' or b['grades']['pt']!='B':continue
        model=models[profiles[str(n)]['profile']]
        with context_scope(model):r=evidence(market[str(n)],b['bar'],b['direction'],model.pt)
        if r:r={k:v for k,v in r.items() if k!='close_tolerance_units'}
        assert r==legacy_trace[str(n)]['witness'],n
        reproduced.append(n)
    save(dest/'range_zero_fact_reproduction.json',dict(cases=reproduced,all_match=True,legacy_complete_predictions_reused=182))
    arms={'range_zero':read(out/'PT同带影线留回证据/automatic_predictions.json')}
    for mode,tolerance,name in [('range',.25,'range_quarter'),('candidate',0,'candidate_zero'),('candidate',.25,'candidate_quarter')]:
        arm=dest/name;arm.mkdir(exist_ok=True);path=arm/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};trace={};sentinel=bool(pred)
        for m in meta:
            n=m['n'];key=str(n)
            if key in pred:continue
            b=base[key];ds=market[key];model=models[profiles[key]['profile']]
            assert digest(ds)==m['sha'] and m['cluster'] not in model.pt['train_sources']
            proof=None;raw=None
            if b['direction']=='long' and b['grades']['pt']=='B':
                with context_scope(model):
                    proof=evidence(ds,b['bar'],b['direction'],model.pt,mode,tolerance)
                    if proof:
                        if n not in raw_cache:
                            f=joint.case_features(ds,b['bar'],b['direction'],model.original[0]['features'])
                            raw_cache[n]=joint.score_entry(f,model.original[0])['pt']
                        raw=raw_cache[n]
            changed=proof is not None and raw=='A';check=not changed and not sentinel
            if changed or check:
                snap=dict(dataset=ds,sha256=m['sha'])
                if n not in control_cache:
                    old=predict(snap,model,False)
                    assert (old['bar'],old['direction'],old['grades'],old['research_horizon'])==(b['bar'],b['direction'],b['grades'],b['group']),n
                    control_cache[n]=True
                new=predict(snap,model,True,mode,tolerance)
                assert (new['bar'],new['direction'])==(b['bar'],b['direction'])
                if check:assert (new['grades'],new['research_horizon'])==(b['grades'],b['group']);sentinel=True
                if changed:assert new['grades']['pt']=='A'
                pred[key]=dict(bar=new['bar'],direction=new['direction'],grades=new['grades'],group=new['research_horizon'],replayed=True)
            else:pred[key]={**b,'replayed':False}
            trace[key]=dict(witness=proof,raw_point_pt=raw,changed=changed,reused=not(changed or check))
            save(path,pred)
            if len(pred)%40==0:print(name,len(pred),flush=True)
        save(arm/'automatic_predictions.json',pred);save(arm/'decision_trace.json',trace)
        result=score(meta,cells,base,pred);save(arm/'automatic_score.json',result);arms[name]=pred;print(name,dict(result['stats']),flush=True)
    summary={name:score(meta,cells,base,pred)['stats'] for name,pred in arms.items()}
    contrasts={}
    for a,b in [('range_zero','range_quarter'),('candidate_zero','candidate_quarter'),('range_zero','candidate_zero'),('range_quarter','candidate_quarter')]:
        contrasts[a+' -> '+b]=score(meta,cells,arms[a],arms[b])
    save(dest/'summary.json',dict(arms=summary,within_factor_contrasts=contrasts,control_reproductions=sorted(control_cache),legacy_fact_reproductions=len(reproduced),spec_sha=digest(spec)))
    print('summary',summary,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
