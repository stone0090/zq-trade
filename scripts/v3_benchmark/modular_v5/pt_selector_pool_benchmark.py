"""Expand training PT hypotheses; reproduce each frozen weighted forest first."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v4 import load
from .research_runtime_v3 import context_scope
from .pt_pool import prepare_expanded
from .pt_retained_witness import review
from .pt_selector_trial import predict
from v5_bound_excursion_replay import prepare
from v5_pressure_pairs import contains_price


def design(records,groups,field):
    samples=[(r,v) for r in records if r['cluster'] in groups for v in r[field][0]]
    X=[v['x'] for r,v in samples]
    y=[np.log1p(abs(v['center']-np.mean(r['truth']))/r[field][1]) for r,v in samples]
    weights=[1/len(r[field][0]) for r,v in samples]
    return X,y,weights


def verify(original,repeated):
    assert original.get_params()==repeated.get_params()
    assert len(original.estimators_)==len(repeated.estimators_)==128
    for a,b in zip(original.estimators_,repeated.estimators_):
        for field in ('feature','threshold','value','children_left','children_right','n_node_samples','weighted_n_node_samples'):
            np.testing.assert_array_equal(getattr(a.tree_,field),getattr(b.tree_,field))


def object_result(pair,selector,truth,highs):
    opts,unit=pair;scores=selector.predict([v['x'] for v in opts]);i=int(np.argsort(scores)[0]);c=float(opts[i]['center'])
    distance=max(truth[0]-c,0.,c-truth[1])/unit
    return dict(center=c,coords=opts[i]['coords'],winner=i,candidate_count=len(opts),
        strict_center_membership=contains_price(c,truth,highs),interval_distance_over_unit=float(distance),
        scores=list(map(float,scores)),candidates=[dict(center=float(v['center']),coords=v['coords']) for v in opts])


def run(study,source,out):
    dest=out/'PT排序器训练候选同步';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json')
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    names=sorted({r['profile'] for r in profiles.values()});models={name:load(study,name) for name in names}
    references=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')}
    records=[]
    for r in references:
        n=r['n'];p=parents[n];key=f"{p['at']}_long";old=prepare(market[str(n)],key,wick=True);new=prepare_expanded(market[str(n)],key,wick=True)
        assert by[n]['split']=='development' and old and new and old[1]==new[1]
        assert digest(plain(old[0]))==digest(plain(new[0][:len(old[0])]))
        records.append(dict(n=n,cluster=r['cluster'],truth=r['arms']['given_both']['band'],old=old,new=new))
    assert len(records)==65
    heads={};fits={}
    for name in names:
        original=models[name].pt['selector'];allowed=set(models[name].pt['train_sources'])
        X,y,weights=design(records,allowed,'old');replica=clone(original).fit(X,y,sample_weight=weights);verify(original,replica)
        Z,target,new_weights=design(records,allowed,'new');head=clone(original).fit(Z,target,sample_weight=new_weights)
        heads[name]=head;fits[name]=dict(exact_frozen_trees_verified=128,old_options=len(X),new_options=len(Z),
            training_cases=sum(r['cluster'] in allowed for r in records),train_clusters=sorted(allowed))
        joblib.dump(dict(model=head,train_sources=sorted(allowed),spec_sha=digest(spec)),dest/f'{name}.joblib')
        print('fit',name,{k:v for k,v in fits[name].items() if k!='train_clusters'},flush=True)
    save(dest/'fit_verification.json',fits)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant']
    object_stats=defaultdict(Counter);object_rows=[]
    for r in records:
        n=r['n'];p=parents[n];name=profiles[str(n)]['profile'];b=models[name]
        assert r['cluster'] not in b.pt['train_sources']
        point=points['records'][f"{n}/{p['at']}_long"];ctx=Context.freeze(market[str(n)],p['at'],'long')
        assert digest(ctx.dataset)==p['sha']==point['input_sha']
        row=dict(n=n,input_sha=point['input_sha'],reference_band=r['truth'],arms={})
        for arm,parent in [('current_machine_parent',point['parent']),('supplied_reference_parent',[p['start'],p['end']])]:
            pair=prepare_expanded(ctx.dataset,f"{p['at']}_long",parent=parent,wick=True);highs={r['High'] for r in ctx.dataset['bars']}
            old=object_result(pair,b.pt['selector'],r['truth'],highs);new=object_result(pair,heads[name],r['truth'],highs)
            row['arms'][arm]=dict(parent=parent,old=old,new=new)
            object_stats[arm].update(total=1,old_strict=old['strict_center_membership'],new_strict=new['strict_center_membership'],gain=new['strict_center_membership'] and not old['strict_center_membership'],loss=old['strict_center_membership'] and not new['strict_center_membership'],old_distance=old['interval_distance_over_unit'],new_distance=new['interval_distance_over_unit'])
        object_rows.append(row)
    save(dest/'object_score.json',dict(stats=object_stats,rows=object_rows,limits='65 development quoted-band examples, source-heldout. Supplied-parent arm diagnostic only. Strict interval misses near an endpoint are not automatically semantic wrong-object errors; continuous distance is also reported.'))
    print('objects',dict(object_stats),flush=True)
    reviewed={};given_stats=defaultdict(Counter);given_rows=[]
    def get(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in reviewed:
            point=points['records'][key];name=profiles[str(n)]['profile'];b=models[name];ctx=Context.freeze(market[str(n)],at,side)
            assert digest(ctx.dataset)==point['input_sha']
            with context_scope(b):
                g,trace=review(ctx.dataset,at,side,point['pre_pt'],{**b.pt,'selector':heads[name]},b.stop,
                               enabled=True,band_mode='candidate',close_tolerance=0)
            reviewed[key]=dict(grades=g,trace=plain(trace))
        return reviewed[key]
    for c in cells:
        if c['dim']!='pt':continue
        n=c['n'];point=points['records'][f"{n}/{c['at']}_{c['side']}"]
        old=point['grades']['pt'];new=get(n,c['at'],c['side'])['grades']['pt'];truth=c['reference']
        for scope in ('all',by[n]['split']):given_stats[scope].update(total=1,old_correct=old==truth,new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
        given_rows.append(dict(n=n,old=old,new=new,reference=truth))
    save(dest/'given_pt_score.json',dict(stats=given_stats,rows=given_rows));print('given',dict(given_stats),flush=True)
    base=read(Path(control['predictions']));path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];model=models[name]
        assert m['cluster'] not in model.pt['train_sources']
        g=get(n,b['bar'],b['direction'])['grades'];changed=g!=b['grades'];check=not changed and not sentinel
        if changed or check:
            result=predict(dict(dataset=market[key],sha256=m['sha']),model,heads[name])
            assert (result['bar'],result['direction'],result['grades'])==(b['bar'],b['direction'],g)
            if check:assert result['research_horizon']==b['group'];sentinel=True
            pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=g,group=result['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'context_reviews.json',reviewed)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
