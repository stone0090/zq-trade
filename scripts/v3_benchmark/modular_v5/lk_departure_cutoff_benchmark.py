"""Same241-context LK cutoff control and one-factor automatic assembly trial."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from unittest.mock import patch
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from . import lk_partial
from .lk_departure_cutoff import candidate_scope,predict
from .lk_ab_partial_runtime import candidate_scope as AB_scope,evaluate as evaluate_AB
from .lk_c_evidence import evaluate as evaluate_C
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .pt_retained_body import candidate_scope as body_scope
from .pt_witness_binding import candidate_scope as binding_scope
from .research_runtime_v3 import context_scope
from .research_runtime_v10 import load,VERSION
from .entry_assessment import assess
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score
import v5_joint_replay as joint


def layers(bundle):
    b9=bundle.previous;b8=b9.previous;b7=b8.previous;b4=b7.previous.previous
    return b8,b7,b4


def point(ds,at,side,bundle,mode,cache):
    b8,b7,b4=layers(bundle);calls=[];receipts=[]
    with numeric_scope(),body_scope(),binding_scope('reaction'),AB_scope(b8.AB_model,'partial15',b7.C_model),candidate_scope(b4.pt['selector'],mode,receipts,cache):
        old=joint.case_features
        def captured(*args,**kwargs):
            r=old(*args,**kwargs);calls.append(r);return r
        with patch.object(joint,'case_features',captured):r=assess(Context.freeze(ds,at,side),b4)
    assert len(calls)==len(receipts)==1
    return r,calls[0],receipts[0]


def run(study,source,out):
    dest=out/'LK按同PT脱离证据条件截断';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];bundles={n:load(study,n) for n in {r['profile'] for r in profiles.values()}};cache={};oldobs={};controls={};checks=Counter()
    # Reproduce old market measurements and all actual old head probabilities.
    # Cached complete grades remain authoritative once every used branch agrees.
    for key,p in points.items():
        n=int(key.split('/')[0]);b=bundles[profiles[str(n)]['profile']];b8,b7,b4=layers(b);assert by[n]['cluster'] not in b4.pt['train_sources'];ctx=Context.freeze(market[str(n)],p['at'],p['side']);receipts=[]
        with context_scope(b4),candidate_scope(b4.pt['selector'],'legacy',receipts,cache):obs=lk_partial.observe(ctx.dataset,ctx.at,ctx.side)
        assert len(receipts)==1 and not receipts[0]['applied'];assert plain(obs)==p['lk_AB15_observation'];AB=evaluate_AB(obs,b8.AB_model,'partial15');C=evaluate_C(obs,b7.C_model)
        assert all(v==p['lk_AB15_evidence'][k] for k,v in AB.items());assert all(v==p['lk_C_evidence'][k] for k,v in C.items())
        oldobs[key]=obs;controls[key]=plain(dict(observation=obs,AB=AB,C=C,cutoff=receipts[0]));checks['old_context_observations_and_AB_C_probabilities_exact']+=1
    save(dest/'legacy_control.json',controls);print('control exact',len(controls),flush=True)
    # One complete old-mode sentinel, not an182-case old replay.
    first=meta[0];r=predict(dict(dataset=market[str(first['n'])],sha256=first['sha']),bundles[profiles[str(first['n'])]['profile']],'legacy');old=base[str(first['n'])];assert (r['bar'],r['direction'],r['entry_sha'],r['grades'],r['research_horizon'])==(old['bar'],old['direction'],old['entry_sha'],old['grades'],old['group']);save(dest/'legacy_full_sentinel.json',r);checks['old_complete_control_sentinels']=1
    path=dest/'partial_context_reviews.json';reviews=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in reviews:continue
        n=int(key.split('/')[0]);b=bundles[profiles[str(n)]['profile']];b8,b7,b4=layers(b);ctx=Context.freeze(market[str(n)],p['at'],p['side']);receipts=[]
        with context_scope(b4),candidate_scope(b4.pt['selector'],'conditional',receipts,cache):obs=lk_partial.observe(ctx.dataset,ctx.at,ctx.side)
        assert len(receipts)==1;AB=evaluate_AB(obs,b8.AB_model,'partial15');C=evaluate_C(obs,b7.C_model);old=controls[key];same=(AB['grade'],C['confirmed_C'])==(old['AB']['grade'],old['C']['confirmed_C'])
        if same:
            grades=p['grades'];trace=p['pt_review'];raw=None;checks['complete_point_assembly_branch_reused']+=1
        else:
            actual,f,t=point(market[str(n)],p['at'],p['side'],b,'conditional',cache);assert f['LK_AB15_observation']==obs and f['LK_AB15_evidence']==AB and f['LK_C_evidence']==C;assert (actual['input_sha'],actual['parent'],actual['rear'])==(p['input_sha'],p['parent'],p['rear']);assert t==receipts[0];grades=actual['grades'];trace=actual['pt_review'];raw=actual;checks['new_point_assembly_executions']+=1
        reviews[key]=plain(dict(input_sha=p['input_sha'],at=p['at'],side=p['side'],parent=p['parent'],rear=p['rear'],grades=grades,pt_review=trace,observation=obs,AB=AB,C=C,cutoff=receipts[0],same_AB_C_grade_branch=same,actual_point_assessment=raw));save(path,reviews)
    save(dest/'context_reviews.json',reviews);save(dest/'measurements_sealed.json',dict(contexts=len(reviews),changed_measurements=[k for k,v in reviews.items() if v['observation']!=controls[k]['observation']],changed_head_branches=[k for k,v in reviews.items() if not v['same_AB_C_grade_branch']],scope='All price evidence and model branches sealed before any GT score; no supplied expected parent/launch enters public producer.'))
    cells=read(study/'full-visits-cells.json');given=defaultdict(Counter)
    for m in meta:
        cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
        for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
    save(dest/'given_context_score.json',dict(stats=given,scope='Reference clocks only, not automatic acceptance.'))
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        old=base[key];point_key=f"{key}/{old['bar']}_{old['direction']}";g=reviews[point_key]['grades'];same=g==old['grades'];check=same and not sentinel
        if same and not check:r={**old,'replayed':False,'reused_from':'recipe10_same_complete_assembly_grades'}
        else:
            actual=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],'conditional');assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
            if check:assert actual['research_horizon']==old['group'];sentinel=True
            r=dict(bar=actual['bar'],direction=actual['direction'],grades=actual['grades'],group=actual['research_horizon'],entry_sha=actual['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=actual['pt_review'],LK_cutoff_decisions=actual['LK_cutoff_decisions']);print('full conditional',m['n'],flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(dest/'automatic_score.json',scores);checks['evidence_cache_entries']=len(cache);save(dest/'checks.json',checks);verify_sources(spec);print('automatic',scores['stats'],flush=True);print('given',dict(given),flush=True);print('checks',checks,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['study','source','out']:p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
