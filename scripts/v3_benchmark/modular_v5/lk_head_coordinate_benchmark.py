"""Original source-nested split heads, changing only head coordinate policy."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from copy import deepcopy
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .lk_head_coordinate import measure
from .lk_partial import FEATURES
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .lk_ab_partial_runtime import evaluate as evaluate_AB,pick
from .lk_c_evidence import evaluate as evaluate_C,should_veto


def run(study,source,out):
    dest=out/'LK物理极值头坐标单因素';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');by={r['n']:r for r in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');points=read(Path(ctl['context_receipts']))['records'];prior=read(out/'LK十五事实联合分级/sealed_choices.json');design=read(out/'LK独立C训练父窗对齐/training_designs.json');oldfit=read(out/'LK头前后中心分级2x2/fit_verification.json');nested=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json');inner={r['path']:r for r in nested}
    for r in nested:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'] and r['blocked'] not in r['train_clusters']
    bundles={n:load(study,n) for n in design};models={};training={};fits={};checks=Counter()
    for name,cohorts in design.items():
        _,_,_,b8,b7,*rest=clock_layers(bundles[name].previous.previous);allowed=set(rest[-1].original[0]['train_clusters']);training[name]=[];models[name]={}
        for row in cohorts['all_market']:
            rec=inner[row['selector_path']];assert by[row['n']]['split']=='development' and row['cluster'] in allowed and rec['blocked']==row['cluster'] and rec['outer']==name and set(rec['train_clusters'])==allowed-{row['cluster']}
            ctx=Context.freeze(market[str(row['n'])],row['at'],row['side']);assert digest(ctx.dataset)==row['input_sha'];r=measure(ctx,row['market_observation']);assert r.status=='measured';checks['original15_training_reproduced']+=1;checks['training_head_changed']+=r.facts['head_changed'];checks['training_boundary_fallback']+=r.facts['coordinate_policy']=='legacy_fallback_boundary_extreme';training[name].append({**row,'head_coordinate_result':r.__dict__})
        for kind,old in [('AB',b8.AB_model),('C',b7.C_model)]:
            rows=[r for r in training[name] if kind=='C' or r['reference_lk'] in ('A','B')];X=[list(r['market_observation']['facts'].values()) for r in rows];Z=[list(r['head_coordinate_result']['facts']['observation']['facts'].values()) for r in rows];y=[r['target_C'] if kind=='C' else r['reference_lk'] for r in rows];proof=oldfit[name+'/'+kind];assert digest(X)==proof['X15_sha'] and digest(y)==proof['targets_sha'];path=dest/f'{name}_{kind}15.joblib'
            if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);model=saved['model']
            else:model=clone(old).fit(Z,y);joblib.dump(dict(model=model,features=list(FEATURES),train_clusters=sorted(allowed),spec_sha=digest(spec)),path)
            for a,b in zip(model,old):assert a.get_params()==b.get_params()
            np.testing.assert_array_equal(model.classes_,old.classes_);models[name][kind]=model;fits[name+'/'+kind]=dict(rows=len(rows),classes=Counter(map(str,y)),X_old_sha=digest(X),X_new_sha=digest(Z),target_sha=digest(y),all_original_parameters_unchanged=True,old_control='Exact matrix/target and pinned current model identity reuse phase62 original AB/C controls')
            print('fit physical head',name,kind,len(rows),flush=True)
    save(dest/'training_designs.json',training);save(dest/'fit_verification.json',fits)
    choices={};observations={}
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
            # Derive the unchanged old observation in the transformed actual window.
            from .lk_partial import partial
            c=Context.freeze(ds,p['at'],side);o=partial(Context.freeze(ds,p['at'],side,p['lk_AB15_observation']['span']));q=measure(c,o)
            assert q.facts['selected_head']==r.facts['selected_head'] and q.facts['coordinate_policy']==r.facts['coordinate_policy'];np.testing.assert_allclose(list(q.facts['observation']['facts'].values()),list(obs['facts'].values()),rtol=1e-8,atol=1e-8);checks['affine_mirror_new15_exact1e8']+=1
    save(dest/'runtime_observations.json',observations);save(dest/'sealed_choices.json',choices)
    stats=defaultdict(Counter);changes=[]
    for c in cells:
        if c['dim']!='lk':continue
        key=f"{c['n']}/{c['at']}_{c['side']}";old=points[key]['grades']['lk'];new=choices[key]['new_LK'];m=by[c['n']]
        for scope in ('all',m['split']):stats[scope].update(total=1,old_correct=old==c['reference'],new_correct=new==c['reference'],gain=new==c['reference'] and old!=c['reference'],loss=old==c['reference'] and new!=c['reference'])
        if old!=new:changes.append(dict(n=c['n'],split=m['split'],at=c['at'],side=c['side'],reference=c['reference'],old=old,new=new,old_correct=old==c['reference'],new_correct=new==c['reference']))
    assert stats['all']['total']==128 and stats['all']['old_correct']==75
    go=stats['all']['new_correct']>75 and all(stats[k]['new_correct']>=stats[k]['old_correct'] for k in ('development','validation'))
    save(dest/'diagnostic_score.json',dict(stats=stats,scored_LK_changes=changes,changed_runtime_contexts=[k for k,c in choices.items() if not c['same_LK']],checks=checks,full_inference_gate=go,full_inference_performed=False,scope='Reference-clock LK diagnostic with current DL and compatibility C/S fallback; source-disjoint folds, all50 validation exposed. Not automatic whole-case score.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('physical head diagnostic',dict(stats),'gate',go,'checks',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
