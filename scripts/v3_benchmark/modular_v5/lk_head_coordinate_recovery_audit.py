"""Complete an interrupted observation audit without refitting or full replay.

Keep every original assertion failure as evidence. This collector records all
transformation failures instead of aborting at the first; it cannot authorize
insertion when any of the originally required invariants fail.
"""
import argparse,hashlib
from pathlib import Path
from copy import deepcopy
from collections import Counter,defaultdict
import joblib,numpy as np
from .audit import read,save
from .contracts import Context,digest
from .lk_head_coordinate import measure
from .lk_partial import partial,FEATURES
from .lk_ab_partial_runtime import evaluate as evaluate_AB,pick
from .lk_c_evidence import evaluate as evaluate_C,should_veto


def same(a,b):
    return a['head']==b['head'] and a.get('peak')==b.get('peak') and a.get('low')==b.get('low') and np.allclose(list(a['facts'].values()),list(b['facts'].values()),rtol=1e-8,atol=1e-8)


def run(study,source,out):
    dest=out/'LK物理极值头坐标单因素';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');points=read(Path(ctl['context_receipts']))['records'];profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');prior=read(out/'LK十五事实联合分级/sealed_choices.json');fits=read(dest/'fit_verification.json');training=read(dest/'training_designs.json');checks=Counter();models={};hashes={}
    for name in training:
        models[name]={}
        for kind in ('AB','C'):
            p=dest/f'{name}_{kind}15.joblib';saved=joblib.load(p);assert saved['spec_sha']==digest(spec) and saved['features']==list(FEATURES);models[name][kind]=saved['model'];hashes[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
            rows=[r for r in training[name] if kind=='C' or r['reference_lk'] in ('A','B')];assert len(rows)==fits[name+'/'+kind]['rows'];assert digest([list(r['head_coordinate_result']['facts']['observation']['facts'].values()) for r in rows])==fits[name+'/'+kind]['X_new_sha']
    observations={};choices={};failures=[]
    for key,p in points.items():
        n=key.split('/')[0];name=profiles[n]['profile'];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha'];r=measure(ctx,p['lk_AB15_observation']);observations[key]=r.__dict__;old=pick(prior[key]['AB'],p['raw_heads']['lk']);old='C' if should_veto({'lk':old},prior[key]['C']) else old;old='不适用' if p['grades']['dl']!='S' else old;assert old==p['grades']['lk'];checks['old_split_exact']+=1
        obs=r.facts['observation'];AB=evaluate_AB(obs,models[name]['AB'],'partial15');C=evaluate_C(obs,models[name]['C']);proposal=pick(AB,p['raw_heads']['lk']);proposal='C' if should_veto({'lk':proposal},C) else proposal;new=proposal if p['grades']['dl']=='S' else '不适用';choices[key]=dict(new_LK=new,proposal_before_DL=proposal,same_LK=new==old,AB=AB,C=C,input_sha=p['input_sha'],context_key=ctx.key)
        if r.status!='measured':checks['runtime_missing']+=1;continue
        checks['original15_runtime_reproduced']+=1;checks['runtime_head_changed']+=r.facts['head_changed'];checks['runtime_boundary_fallback']+=r.facts['coordinate_policy']=='legacy_fallback_boundary_extreme'
        for scale,offset,side in ((2.,17.,p['side']),(-2.,1000.,'short' if p['side']=='long' else 'long')):
            ds=deepcopy(ctx.dataset)
            for b in ds['bars']:
                hi,lo=b['High'],b['Low']
                for k in ('Open','Close'):b[k]=offset+scale*b[k]
                b['High']=max(offset+scale*hi,offset+scale*lo);b['Low']=min(offset+scale*hi,offset+scale*lo)
            c=Context.freeze(ds,p['at'],side);o=partial(Context.freeze(ds,p['at'],side,p['lk_AB15_observation']['span']));q=measure(c,o);oldok=same(o,p['lk_AB15_observation']);newok=same(q.facts['observation'],obs) and q.facts['coordinate_policy']==r.facts['coordinate_policy'];checks.update(transforms=1,old15_transform_exact=bool(oldok),new15_transform_exact=bool(newok),head_coordinate_transform_exact=q.facts['selected_head']==r.facts['selected_head'])
            if not oldok or not newok:
                failures.append(dict(key=key,input_sha=p['input_sha'],scale=scale,offset=offset,side=side,old_invariant=bool(oldok),new_invariant=bool(newok),original_old=p['lk_AB15_observation'],transformed_old=o,original_new=obs,transformed_new=q.facts['observation']))
    save(dest/'runtime_observations.json',observations);save(dest/'sealed_choices.json',choices);save(dest/'transformation_failures.json',dict(failures=failures,checks=checks,scope='Original1e-8 tolerance unchanged; all mismatches retained, no test relaxed. No model refits or full replay.'))
    stats=defaultdict(Counter);changes=[]
    for c in cells:
        if c['dim']!='lk':continue
        key=f"{c['n']}/{c['at']}_{c['side']}";old=points[key]['grades']['lk'];new=choices[key]['new_LK'];m=by[c['n']]
        for scope in ('all',m['split']):stats[scope].update(total=1,old_correct=old==c['reference'],new_correct=new==c['reference'],gain=new==c['reference'] and old!=c['reference'],loss=old==c['reference'] and new!=c['reference'])
        if old!=new:changes.append(dict(n=c['n'],split=m['split'],at=c['at'],side=c['side'],reference=c['reference'],old=old,new=new,old_correct=old==c['reference'],new_correct=new==c['reference']))
    assert stats['all']['total']==128 and stats['all']['old_correct']==75
    score_gate=stats['all']['new_correct']>75 and all(stats[k]['new_correct']>=stats[k]['old_correct'] for k in ('development','validation'));invariant_gate=checks['new15_transform_exact']==checks['transforms']
    save(dest/'diagnostic_score.json',dict(stats=stats,scored_LK_changes=changes,changed_runtime_contexts=[k for k,c in choices.items() if not c['same_LK']],checks=checks,score_gate=score_gate,invariant_gate=invariant_gate,full_inference_gate=score_gate and invariant_gate,full_inference_performed=False,recovered_after_first_invariant_failure=True,model_hashes=hashes,scope='Diagnostic only: source held-out fitted heads at reference clocks, currentDL/compatibility C-S fallback. Transformation failures disqualify insertion regardless of score. All validation exposed; no automatic acceptance.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    for p,h in hashes.items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h
    print('recovered head diagnostic',dict(stats),'score gate',score_gate,'invariants',invariant_gate,'checks',dict(checks),'failures',len(failures),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
