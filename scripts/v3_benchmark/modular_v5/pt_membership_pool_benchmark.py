"""Change only training pool coverage for the fixed membership objective."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .pt_selector_pool_benchmark import verify
from .pt_interval_membership import ProbabilityCost
from .pt_reaction_numeric import candidate_scope
from .pt_reaction_candidates import prepare


def run(study,source,out):
    previous=out/'PT区间归属概率排序';dest=out/'PT归属概率训练候选同步';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');meta={r['n']:r for r in read(study/'manifest.json')};points=read(Path(ctl['context_receipts']))['records'];refs=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows'];parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};raw={r['n']:r for r in read(out/'父窗重复反应候选/market_candidates.json')};matrices=read(previous/'training_matrices.json');fits0=read(previous/'fit_verification.json');targets=read(out/'PT排序目标区间距离/training_targets.json')['development'];case_indices={n:[i for i,r in enumerate(targets) if r['n']==n] for n in {r['n'] for r in targets}};records=[]
    for ref in refs:
        n=ref['n'];p=parents[n];ctx=Context.freeze(market[str(n)],p['at'],'long');assert meta[n]['split']=='development' and digest(ctx.dataset)==p['sha']==raw[n]['input_sha']
        with candidate_scope():pair=prepare(ctx.dataset,f"{p['at']}_long",parent=raw[n]['main'],wick=True)
        options,unit=pair;indices=case_indices[n];prefix=options[:len(indices)];assert [o['center'] for o in prefix]==[targets[i]['center'] for i in indices];np.testing.assert_array_equal([o['x'] for o in prefix],[matrices['development']['X'][i] for i in indices])
        records.append(dict(n=n,cluster=ref['cluster'],truth=ref['arms']['given_both']['band'],parent=raw[n]['main'],unit=float(unit),old_count=len(indices),options=options))
    save(dest/'training_candidate_records.json',records)
    models={};originals={};fits={};designs={}
    for name,oldmatrix in matrices.items():
        saved=joblib.load(previous/f'{name}.joblib');old=saved['model'];allowed=set(saved['train_sources']);assert allowed==set(fits0[name]['train_sources']);replica=clone(old).fit(oldmatrix['X'],oldmatrix['inside'],sample_weight=oldmatrix['weights']);verify(old,replica);originals[name]=ProbabilityCost(old)
        samples=[(r,o) for r in records if r['cluster'] in allowed for o in r['options']];X=[o['x'] for r,o in samples];y=[r['truth'][0]<=o['center']<=r['truth'][1] for r,o in samples];weights=[1/len(r['options']) for r,o in samples];path=dest/f'{name}.joblib'
        if path.exists():v=joblib.load(path);assert v['spec_sha']==digest(spec);head=v['model']
        else:head=clone(old).fit(X,y,sample_weight=weights);joblib.dump(dict(model=head,train_sources=sorted(allowed),spec_sha=digest(spec),objective='unchanged_boolean_interval_membership'),path)
        assert head.get_params()==old.get_params();np.testing.assert_array_equal(head.classes_,old.classes_);models[name]=ProbabilityCost(head);fits[name]=dict(old128classifier_trees_exact=True,old_rows=len(oldmatrix['X']),new_rows=len(X),old_positive=sum(oldmatrix['inside']),new_positive=sum(y),features=len(X[0]),train_sources=sorted(allowed),matrix_sha=digest(X),target_sha=digest(list(map(bool,y))),weights_sha=digest(weights),parameters_unchanged=True);designs[name]=dict(X=X,inside=list(map(bool,y)),weights=weights,sample_case_order=[r['n'] for r,o in samples]);print('fit pool membership',name,len(oldmatrix['X']),'->',len(X),flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_matrices.json',designs);oldchoices=read(previous/'sealed_market_choices.json');sealed={};checks=Counter()
    for ref in refs:
        n=ref['n'];p=parents[n];key=f"{n}/{p['at']}_long";name=profiles[str(n)]['profile'];ctx=Context.freeze(market[str(n)],p['at'],'long');point=points[key];assert ref['cluster'] not in fits[name]['train_sources'] and digest(ctx.dataset)==point['input_sha']
        with candidate_scope():pair=prepare(ctx.dataset,f"{p['at']}_long",parent=point['parent'],wick=True)
        options,unit=pair;X=[o['x'] for o in options];old=originals[name].predict(X);new=models[name].predict(X);prior=oldchoices[key];assert [(o['center'],list(o['coords'])) for o in options]==[(o['center'],o['coords']) for o in prior['candidates']];np.testing.assert_allclose(old,[o['new_cost'] for o in prior['candidates']],rtol=1e-12,atol=1e-12);oi=int(np.argsort(old)[0]);ni=int(np.argsort(new)[0]);assert oi==prior['new_index'];checks['same_current_pool_and_phase66_prediction_exact']+=1
        sealed[key]=dict(n=n,input_sha=point['input_sha'],parent=point['parent'],unit=float(unit),old_index=oi,new_index=ni,candidates=[dict(center=float(o['center']),coords=list(o['coords']),old_cost=float(a),new_cost=float(b)) for o,a,b in zip(options,old,new)])
    save(dest/'sealed_market_choices.json',sealed);stats=Counter();rows=[]
    for ref in refs:
        n=ref['n'];p=parents[n];v=sealed[f"{n}/{p['at']}_long"];a,b=ref['arms']['given_both']['band'];old=v['candidates'][v['old_index']];new=v['candidates'][v['new_index']];x=a<=old['center']<=b;z=a<=new['center']<=b;distance=lambda c:max(a-c,0.,c-b)/v['unit'];stats.update(cases=1,old_inside=x,new_inside=z,gain=z and not x,loss=x and not z,selected_object_changed=old['center']!=new['center'],old_distance=distance(old['center']),new_distance=distance(new['center']));rows.append(dict(**v,reference_band=[a,b],old_inside=x,new_inside=z,old_distance=distance(old['center']),new_distance=distance(new['center'])))
    prev=read(previous/'object_score.json')['stats'];assert stats['old_inside']==prev['new_inside']==46 and np.isclose(stats['old_distance'],prev['new_distance'],rtol=1e-12)
    gate=stats['new_inside']>46 and stats['new_distance']<=stats['old_distance'];save(dest/'object_score.json',dict(stats=stats,rows=rows,checks=checks,full_insertion_gate=gate,full_inference_performed=False,scope='65development price intervals only. Same originalraw training parents, only train option pool expanded; fixed current numeric inference parents/options. Comparison to rejected phase66 diagnostic, not a new active control. Not semantic or automatic acceptance.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('pool membership objects',dict(stats),'gate',gate,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
