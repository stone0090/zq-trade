"""Change rank target from distance to band midpoint to distance to interval."""
import argparse
from pathlib import Path
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest
from .research_runtime_v4 import load
from .pt_selector_pool_benchmark import design,verify
from .pt_rank_evaluation import evaluate
from v5_bound_excursion_replay import prepare


def run(study,source,out):
    dest=out/'PT排序目标区间距离';spec=read(dest/'spec.json');meta={m['n']:m for m in read(study/'manifest.json')}
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})}
    refs=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows'];parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')}
    records=[]
    for r in refs:
        n=r['n'];p=parents[n];pair=prepare(market[str(n)],f"{p['at']}_long",wick=True)
        assert meta[n]['split']=='development' and pair
        records.append(dict(n=n,cluster=r['cluster'],truth=r['arms']['given_both']['band'],old=pair))
    assert len(records)==65
    heads={};fits={};designs={}
    for name,b in models.items():
        allowed=set(b.pt['train_sources']);original=b.pt['selector'];X,y,weights=design(records,allowed,'old')
        replica=clone(original).fit(X,y,sample_weight=weights);verify(original,replica)
        samples=[(r,v) for r in records if r['cluster'] in allowed for v in r['old'][0]]
        target=[float(np.log1p(max(r['truth'][0]-v['center'],0.,v['center']-r['truth'][1])/r['old'][1])) for r,v in samples]
        head=clone(original).fit(X,target,sample_weight=weights);heads[name]=head
        fits[name]=dict(exact_frozen_weighted_trees_verified=128,cases=sum(r['cluster'] in allowed for r in records),options=len(X),zero_interval_targets=sum(t==0. for t in target),same_features_and_weights=True)
        designs[name]=[dict(n=r['n'],center=float(v['center']),midpoint_target=float(y[i]),interval_target=target[i],weight=weights[i]) for i,(r,v) in enumerate(samples)]
        joblib.dump(dict(model=head,train_sources=sorted(allowed),spec_sha=digest(spec)),dest/f'{name}.joblib')
        print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_targets.json',designs)
    evaluate(study,source,out,dest,models,heads,records)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
