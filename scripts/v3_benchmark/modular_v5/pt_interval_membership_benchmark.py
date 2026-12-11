"""Fixed65 band-object diagnostic before any complete14 selector insertion."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .pt_selector_pool_benchmark import design,verify
from .pt_interval_membership import fit,ProbabilityCost
from .pt_reaction_numeric import candidate_scope
from .pt_reaction_candidates import prepare as current_prepare
from v5_bound_excursion_replay import prepare as old_prepare


def run(study,source,out):
    dest=out/'PT区间归属概率排序';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    points=read(Path(ctl['context_receipts']))['records'];market=read(source/'读图行情.json');meta={r['n']:r for r in read(study/'manifest.json')};profiles=read(study/'learned-events.json');parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};raw={r['n']:r for r in read(out/'父窗重复反应候选/market_candidates.json')};refs=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows'];old_targets=read(out/'PT排序目标区间距离/training_targets.json');pools=read(out/'PT当前价格对象分解审计/market_pools.json')['records'];baseline=read(out/'PT当前价格对象分解审计/reference65_score.json');records=[]
    for ref in refs:
        n=ref['n'];p=parents[n];ctx=Context.freeze(market[str(n)],p['at'],'long');assert meta[n]['split']=='development' and digest(ctx.dataset)==p['sha']==raw[n]['input_sha'];pair=old_prepare(ctx.dataset,f"{p['at']}_long",parent=raw[n]['main'],wick=True);assert pair
        records.append(dict(n=n,cluster=ref['cluster'],truth=ref['arms']['given_both']['band'],old=pair))
    assert len(records)==65
    bundles={name:load(study,name) for name in sorted({p['profile'] for p in profiles.values()})};heads={};fits={};matrices={};oldselectors={}
    for name,b in bundles.items():
        b4=clock_layers(b.previous.previous)[-1];allowed=set(b4.pt['train_sources']);original=b4.pt['selector'];oldselectors[name]=original;X,y,weights=design(records,allowed,'old');samples=[(r,v) for r in records if r['cluster'] in allowed for v in r['old'][0]];previous=old_targets[name]
        assert [(r['n'],v['center']) for r,v in samples]==[(r['n'],r['center']) for r in previous]
        np.testing.assert_array_equal(y,[r['midpoint_target'] for r in previous]);np.testing.assert_array_equal(weights,[r['weight'] for r in previous])
        repeat=clone(original).fit(X,y,sample_weight=weights);verify(original,repeat)
        target=[r['truth'][0]<=v['center']<=r['truth'][1] for r,v in samples];assert target==[r['interval_target']==0. for r in previous]
        path=dest/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:head=fit(original,X,target,weights);joblib.dump(dict(model=head,features=len(X[0]),train_sources=sorted(allowed),spec_sha=digest(spec)),path)
        for k,v in original.get_params().items():
            if k!='criterion':assert head.get_params()[k]==v
        assert head.class_weight is None;heads[name]=ProbabilityCost(head);fits[name]=dict(cases=len({r['n'] for r,v in samples}),rows=len(X),features=len(X[0]),targets=Counter(map(str,target)),old_forest_128_trees_exact=True,all_shared_parameters_exact=True,loss='squared_error_midpoint_distance -> gini_boolean_interval_membership',matrix_sha=digest(X),old_target_sha=digest(list(map(float,y))),new_target_sha=digest(list(map(bool,target))),weights_sha=digest(weights),train_sources=sorted(allowed));matrices[name]=dict(X=X,midpoint_target=list(map(float,y)),inside=list(map(bool,target)),weights=weights,sample_case_order=[r['n'] for r,v in samples]);print('fit interval probability',name,len(X),flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_matrices.json',matrices);sealed={};controls=Counter()
    for r in records:
        n=r['n'];p=parents[n];key=f"{n}/{p['at']}_long";name=profiles[str(n)]['profile'];point=points[key];ctx=Context.freeze(market[str(n)],p['at'],'long');assert r['cluster'] not in fits[name]['train_sources'] and digest(ctx.dataset)==point['input_sha']
        with candidate_scope():pair=current_prepare(ctx.dataset,f"{p['at']}_long",parent=point['parent'],wick=True)
        options,unit=pair;old=oldselectors[name].predict([v['x'] for v in options]);new=heads[name].predict([v['x'] for v in options]);cached=pools[key];assert cached['status']=='measured' and cached['facts']['unit']==unit
        assert [(float(v['center']),list(v['coords'])) for v in options]==[(v['center'],v['coords']) for v in cached['facts']['candidates']];np.testing.assert_allclose(old,[v['selection_cost'] for v in cached['facts']['candidates']],rtol=1e-12,atol=1e-12);oi=int(np.argsort(old)[0]);ni=int(np.argsort(new)[0]);assert oi==cached['facts']['winner_index'];controls['current_pool_and_old_selection_exact']+=1
        sealed[key]=dict(n=n,input_sha=point['input_sha'],parent=point['parent'],unit=float(unit),old_index=oi,new_index=ni,candidates=[dict(center=float(v['center']),coords=list(v['coords']),old_cost=float(a),new_cost=float(b)) for v,a,b in zip(options,old,new)])
    save(dest/'sealed_market_choices.json',sealed);stats=Counter();rows=[]
    for r in records:
        n=r['n'];p=parents[n];key=f"{n}/{p['at']}_long";v=sealed[key];a,b=r['truth'];old=v['candidates'][v['old_index']];new=v['candidates'][v['new_index']];x=a<=old['center']<=b;z=a<=new['center']<=b;distance=lambda c:max(a-c,0.,c-b)/v['unit'];stats.update(cases=1,old_inside=x,new_inside=z,gain=z and not x,loss=x and not z,selected_object_changed=old['center']!=new['center'],old_distance=distance(old['center']),new_distance=distance(new['center']));rows.append(dict(**v,reference_band=r['truth'],old_inside=x,new_inside=z,old_distance=distance(old['center']),new_distance=distance(new['center'])))
    assert stats['old_inside']==baseline['stats']['all']['selected_inside']==45
    go=stats['new_inside']>45 and stats['new_distance']<=stats['old_distance']
    save(dest/'object_score.json',dict(stats=stats,rows=rows,controls=controls,full_insertion_gate=go,full_inference_performed=False,scope='65 exposed development price intervals with source-heldout selectors and current numeric pool/current automatic parent at supplied clocks. Strict raw-float center membership and normalized distance; no quoted-endpoint adjustment. This proxy does not certify semantic object or automatic grade/whole-case improvement. No validation price labels available.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('interval probability objects',dict(stats),'full gate',go,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
