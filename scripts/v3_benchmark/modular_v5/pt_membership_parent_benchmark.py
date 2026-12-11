"""Only training parent domain changes, keeping numeric pool and binary loss."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .pt_market_input import PTMarketInput
from .pt_interval_membership import ProbabilityCost
from .pt_selector_pool_benchmark import verify
from .pt_reaction_numeric import candidate_scope
from .pt_reaction_candidates import prepare


def run(study,source,out):
    previous=out/'PT归属概率训练候选同步';best=out/'PT区间归属概率排序';dest=out/'PT归属概率训练父窗同步';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');points=read(Path(ctl['context_receipts']))['records'];parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};records=read(previous/'training_candidate_records.json');design0=read(previous/'training_matrices.json');fit0=read(previous/'fit_verification.json');nested=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json');inner={(r['outer'],r['blocked']):r for r in nested}
    for r in nested:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'] and r['blocked'] not in r['train_clusters']
    training={};fits={};matrices={};heads={};originals={};checks=Counter();producer=PTMarketInput();inner_models={}
    for name,matrix in design0.items():
        saved=joblib.load(previous/f'{name}.joblib');old=saved['model'];allowed=set(saved['train_sources']);assert allowed==set(fit0[name]['train_sources']);verify(old,clone(old).fit(matrix['X'],matrix['inside'],sample_weight=matrix['weights']));originals[name]=ProbabilityCost(old)
        cache=read(out/f'PT当前数值候选训练域2x2/training_{name}.json')['current_numeric'];cached={(r['n'],r['key']):r for r in cache};rows=[]
        for ref in records:
            if ref['cluster'] not in allowed:continue
            n=ref['n'];p=parents[n];key=f"{p['at']}_long";ctx=Context.freeze(market[str(n)],p['at'],'long');assert digest(ctx.dataset)==p['sha'];receipt=inner[name,ref['cluster']];assert set(receipt['train_clusters'])==allowed-{ref['cluster']};r=cached.get((n,key))
            if r is not None:
                assert r['input_sha']==p['sha'] and r['cluster']==ref['cluster'] and r['selector_path']==receipt['path'];observation=r['result'];origin='completed_source_nested_current_numeric';checks['cached_parent_receipts_reused']+=1
            else:
                path=receipt['path']
                if path not in inner_models:
                    v=joblib.load(path);assert v['identity']==receipt['identity'];inner_models[path]=v['model']
                observation=producer.produce(ctx,inner_models[path]).__dict__;origin='new_market_only_existing_inner_selector';checks['new_missing_parent_observations']+=1
            assert observation['status']=='measured' and observation['spans']['raw_parent']==ref['parent'];parent=observation['spans']['parent_hypothesis']
            with candidate_scope():pair=prepare(ctx.dataset,key,parent=parent,wick=True)
            options,unit=pair;rows.append(dict(n=n,cluster=ref['cluster'],truth=ref['truth'],input_sha=p['sha'],raw_parent=ref['parent'],parent=parent,parent_origin=origin,selector_receipt=receipt['path'],options=options,unit=float(unit)));checks['training_parent_changed']+=parent!=ref['parent']
        assert len(rows)==len(set(matrix['sample_case_order']));training[name]=rows;samples=[(r,o) for r in rows for o in r['options']];X=[o['x'] for r,o in samples];y=[r['truth'][0]<=o['center']<=r['truth'][1] for r,o in samples];weights=[1/len(r['options']) for r,o in samples];path=dest/f'{name}.joblib'
        if path.exists():v=joblib.load(path);assert v['spec_sha']==digest(spec);model=v['model']
        else:model=clone(old).fit(X,y,sample_weight=weights);joblib.dump(dict(model=model,train_sources=sorted(allowed),spec_sha=digest(spec)),path)
        assert model.get_params()==old.get_params();np.testing.assert_array_equal(model.classes_,old.classes_);heads[name]=ProbabilityCost(model);fits[name]=dict(old128classifier_trees_exact=True,cases=len(rows),old_rows=len(matrix['X']),new_rows=len(X),features=len(X[0]),train_sources=sorted(allowed),matrix_sha=digest(X),target_sha=digest(list(map(bool,y))),weight_sha=digest(weights),parent_changed=sum(r['parent']!=r['raw_parent'] for r in rows));matrices[name]=dict(X=X,inside=list(map(bool,y)),weights=weights,sample_case_order=[r['n'] for r,o in samples]);print('fit parent membership',name,len(matrix['X']),'->',len(X),flush=True)
    save(dest/'training_candidate_records.json',training);save(dest/'training_matrices.json',matrices);save(dest/'fit_verification.json',fits);oldchoices=read(previous/'sealed_market_choices.json');sealed={}
    for ref in records:
        n=ref['n'];p=parents[n];key=f"{n}/{p['at']}_long";name=profiles[str(n)]['profile'];ctx=Context.freeze(market[str(n)],p['at'],'long');point=points[key];assert ref['cluster'] not in fits[name]['train_sources']
        with candidate_scope():pair=prepare(ctx.dataset,f"{p['at']}_long",parent=point['parent'],wick=True)
        options,unit=pair;X=[o['x'] for o in options];old=originals[name].predict(X);new=heads[name].predict(X);prior=oldchoices[key];assert [(o['center'],list(o['coords'])) for o in options]==[(o['center'],o['coords']) for o in prior['candidates']];np.testing.assert_allclose(old,[o['new_cost'] for o in prior['candidates']],rtol=1e-12,atol=1e-12);oi=int(np.argsort(old)[0]);ni=int(np.argsort(new)[0]);assert oi==prior['new_index'];checks['current_pool_phase67_predictions_exact']+=1
        sealed[key]=dict(n=n,input_sha=point['input_sha'],parent=point['parent'],unit=float(unit),old_index=oi,new_index=ni,candidates=[dict(center=float(o['center']),coords=list(o['coords']),old_cost=float(a),new_cost=float(b)) for o,a,b in zip(options,old,new)])
    save(dest/'sealed_market_choices.json',sealed);stats=Counter();scored=[]
    for ref in records:
        n=ref['n'];p=parents[n];v=sealed[f"{n}/{p['at']}_long"];a,b=ref['truth'];old=v['candidates'][v['old_index']];new=v['candidates'][v['new_index']];x=a<=old['center']<=b;z=a<=new['center']<=b;distance=lambda c:max(a-c,0.,c-b)/v['unit'];stats.update(cases=1,old_inside=x,new_inside=z,gain=z and not x,loss=x and not z,selected_object_changed=old['center']!=new['center'],old_distance=distance(old['center']),new_distance=distance(new['center']));scored.append(dict(**v,reference_band=[a,b],old_inside=x,new_inside=z,old_distance=distance(old['center']),new_distance=distance(new['center'])))
    prev=read(previous/'object_score.json')['stats'];bestscore=read(best/'object_score.json')['stats'];assert stats['old_inside']==prev['new_inside']==43 and np.isclose(stats['old_distance'],prev['new_distance'],rtol=1e-12);gate=stats['new_inside']>bestscore['new_inside'] and stats['new_distance']<=bestscore['new_distance']
    save(dest/'object_score.json',dict(stats=stats,rows=scored,checks=checks,best_prior_candidate_score=dict(strict=bestscore['new_inside'],distance=bestscore['new_distance']),full_insertion_gate=gate,full_inference_performed=False,scope='Only source-nested training parent changed; same65development bands/source groups/numeric pool/objective/parameters. Supplied-clock65 price proxy only, not automatic acceptance. Missing grade-cohort41/141 retained using existing source-excluded inner selectors, no new inner fits.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('parent membership objects',dict(stats),'gate',gate,'checks',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
