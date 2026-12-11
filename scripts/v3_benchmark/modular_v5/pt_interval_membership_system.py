"""Actual recipe14 policy insertion after the frozen candidate-level gate."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import joblib
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .research_runtime_v14 import load
from .pt_interval_membership import ProbabilityCost
from .pt_selector_only_runtime import point,predict,policy
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'PT区间归属概率排序';spec=read(dest/'system_spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    assert read(dest/'object_score.json')['full_insertion_gate']
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];old_guards=read(out/'PT当前数值候选训练域2x2/policy_guards.json');names={p['profile'] for p in profiles.values()};bundles={n:load(study,n) for n in names};heads={n:ProbabilityCost(joblib.load(dest/f'{n}.joblib')['model']) for n in names}
    controls=[]
    for n in (52,54,136):
        a=base[str(n)];key=f"{n}/{a['bar']}_{a['direction']}";p=points[key];r,f=point(market[str(n)],a['bar'],a['direction'],bundles[profiles[str(n)]['profile']]);assert (r['input_sha'],r['parent'],r['rear'],r['grades'],r['pt_review'])==(p['input_sha'],p['parent'],p['rear'],p['grades'],p['pt_review']);assert r['lk_AB15_observation']==p['lk_AB15_observation'];controls.append(n)
    m=next(m for m in meta if m['n']==52);a=predict(dict(dataset=market['52'],sha256=m['sha']),bundles[profiles['52']['profile']]);assert (a['bar'],a['direction'],a['entry_sha'],a['grades'],a['research_horizon'])==(base['52']['bar'],base['52']['direction'],base['52']['entry_sha'],base['52']['grades'],base['52']['group']);save(dest/'disabled_controls.json',dict(actual_points=controls,actual_full=52,all_fields_exact=True))
    path=dest/'partial_policy_choices.json';choices=read(path) if path.exists() else {};checks=Counter()
    for key,p in points.items():
        if key in choices:continue
        old=old_guards[key]
        if not old['applicable']:
            choices[key]=dict(applicable=False,new_PT=p['grades']['pt'],trace=p['pt_review'],same_PT=True,reason=old['reason']);save(path,choices);continue
        branch=old['branches']['B' if p['pt_review']['prob']>.5 else 'A'];assert {**branch['trace'],'prob':p['pt_review']['prob']}==p['pt_review'] and branch['final_PT']==p['grades']['pt'];checks['completed_original_policy_trace_reused_exact']+=1
        n=key.split('/')[0];name=profiles[n]['profile'];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha'];r=policy(ctx,bundles[name],p,heads[name]);assert r['call']['selector_replaced'];choices[key]=dict(applicable=True,new_PT=r['final_PT'],trace=plain(r['trace']),same_PT=r['final_PT']==p['grades']['pt'],policy=r);save(path,choices)
        if len(choices)%40==0:print('selector policy',len(choices),flush=True)
    checks['completed_original_policy_trace_reused_exact']=sum(c['applicable'] for c in choices.values())
    save(dest/'sealed_policy_choices.json',choices);save(dest/'policy_control_reuse.json',checks)
    path=dest/'partial_contexts.json';reviews=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in reviews:continue
        c=choices[key];n=key.split('/')[0]
        if c['same_PT']:r={**p,'reused_from':'recipe14_same_final_PT_and_fixed_stop_row_facts'}
        else:
            r,f=point(market[n],p['at'],p['side'],bundles[profiles[n]['profile']],heads[profiles[n]['profile']]);assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert r['grades']['pt']==c['new_PT'] and all(r['grades'][d]==p['grades'][d] for d in ('dl','lk'));assert r['pt_review']==c['trace'];assert r['lk_AB15_observation']==p['lk_AB15_observation'];r['reused_from']=None
            for field in ('PT_object_v9','measurement_roles','DL_bridge_qualification'):
                if field in p and field!='PT_object_v9':r[field]=p[field]
            print('selector point',key,p['grades']['pt'],'->',r['grades']['pt'],flush=True)
        original_object=r.pop('PT_object_v9',p.get('PT_object_v9'))
        r['DL_original_PT_proposal']=original_object
        historical={k:r.pop(k) for k in ('pre_pt','initial_assembly') if k in r};r['previous_PT_intermediate_receipt']=dict(origin=r['reused_from'],fields=historical,scope='Previous intermediate fields; not a new PT object measurement')
        r['pt_review']=c['trace'];r['PT_review_object']=c['policy']['call']['PT_review_object'] if c['applicable'] else None
        r['measurement_roles']='DL bridge keeps original-selector PT proposal; PT review uses changed selector. Both keep original market parent; the two price objects need not coincide.'
        r['PT_selector_trial']=dict(applicable=c['applicable'],new_PT=c['new_PT'],scope='Only actual PT-review selector replaced. Shared parent, DL bridge, LK/clock remain original. Current PT review object has separate named receipt.');reviews[key]=plain(r);save(path,reviews)
    save(dest/'context_receipts.json',dict(records=reviews,scope='Actual current14 changed PT branches; identical final_PT reuses downstream fixed-row stop results. Given clocks are diagnostic only.'))
    path=dest/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
    for m in meta:
        n=str(m['n'])
        if n in pred:continue
        old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";g=reviews[key]['grades'];same=g==old['grades'];check=same and not sentinel
        if same and not check:a={**old,'replayed':False,'reused_from':'recipe14_identical_all6_with_same_clock_parent'}
        else:
            name=profiles[n]['profile'];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[name]);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],g)
            if check:assert actual['research_horizon']==old['group'];sentinel=True
            a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=g,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check,selector_calls=actual['PT_selector_only_calls']);print('selector full',n,flush=True)
        pred[n]=a;save(path,pred)
    save(dest/'automatic_predictions.json',pred);sc=score(meta,cells,base,pred);save(dest/'automatic_score.json',sc);given=defaultdict(Counter);dims=defaultdict(Counter)
    for m in meta:
        hits=[]
        for c in [c for c in cells if c['n']==m['n']]:
            hit=reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'];hits.append(hit);dims[c['dim']].update(total=1,correct=hit)
        for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
    save(dest/'given_context_score.json',dict(stats=given,dimensions=dims,unscored_items=491));print('selector automatic',sc['stats'],'given',dict(given),flush=True)
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
