"""Measure a small signed price-object ranker by source-blocked predictions.

No identifiers, dates, reference fields or downstream grades enter one candidate's
features. The train/validation/test scope and held-source membership are layered
outside the price model. The classification penalty is fixed for this trial.
"""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import math

ROOT=Path(__file__).resolve().parent
p=spec_from_file_location('order',ROOT/'10_排序单因素.py')
ordering=module_from_spec(p)
p.loader.exec_module(ordering)
bench=ordering.bench
OUT=bench.FORENSICS
read,sha,save_once=bench.read,bench.sha,bench.save_once

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FIELDS = ('outer_side_price','from_last_close','from_expected_action','crossed_at_assessment',
          'outward_occupancy','touch_age','named_span','count',
          'signed_price_ge_real_peak','exact_price_support','prior_cross_rate')


def neg_log(value):
    return math.copysign(math.log1p(abs(value)),value)


def market_features(ctx,unit,candidate):
    a,b=ctx.parent
    bars=ctx.dataset['bars']
    sign=1 if ctx.side=='long' else -1
    top='High' if sign==1 else 'Low'
    high=np.fromiter((sign*row[top] for row in bars[a:b+1]),float)
    center=sign*candidate['center']
    cap=max(sign*p for p in candidate['band'])
    last=sign*bars[b]['Close']
    final=sign*bars[ctx.at]['Close']
    primary=(last<=cap<final) if b<ctx.at else False
    pivot=[k['peak'] for k in candidate['accepted']]
    visited=[high[i-a] for i in pivot]
    recency=(b-(candidate['last_probe'] if candidate['last_probe'] is not None else a))/(b-a+1)
    span=(max(pivot)-min(pivot))/(b-a+1)
    p=candidate['center']
    touching=sum(any(bars[j]['Low']<=p<=bars[j]['High'] for j in g['contacts'])
                 for g in candidate['accepted'])
    result=[
        neg_log((center-np.quantile(high,.95))/unit),
        neg_log((center-last)/unit),
        neg_log((center-final)/unit),
        float(primary),float(candidate['occupancy']),recency,span,
        math.log1p(len(pivot)),
        neg_log((center-np.median(visited))/unit),
        touching/len(visited),
        (len(candidate['body_cross'])+len(candidate['gap_cross']))/(b-a+1),
    ]
    assert len(result)==len(FIELDS) and np.all(np.isfinite(result))
    return result


def raw_case(row, ref, expected, extension=False):
    ctx,_,_=bench.coordinate(row,ref,'reference_DL')
    result=bench.analyze(ctx).facts
    pool=ordering.considered(result)
    base=ordering.ranking(pool,result,ctx)['launch_side']
    options=[c for c in pool if c['eligible']]
    matrix=[market_features(ctx,result['unit'],c) for c in options]
    targets=[bench.inside(c,ref) if expected is True else False for c in options]
    return dict(id=ref['id'],group=row['cluster'],symbol=row['dataset']['symbol'],market=row['dataset']['market'],
        origin=row['origin'],side=ref['side'],index=ref['n'],options=options,matrix=matrix,targets=targets,
        grade=ref['grade'],expected=expected,base=base,reference=ref,extension=extension)


def leakage_groups(rows):
    parent={i:i for i in range(len(rows))}
    def root(i):
        while parent[i]!=i:
            i=parent[i]
        return i
    by={}
    for i,r in enumerate(rows):
        for key in (('source',r['group']),('instrument',r['market'],r['symbol'])):
            if key in by:
                parent[root(i)]=root(by[key])
            else:
                by[key]=i
    return [root(i) for i in range(len(rows))]


def fit(rows):
    selected=[r for r in rows if r['expected'] is True and any(r['targets']) and not all(r['targets'])]
    values=[]; labels=[]; weights=[]
    source_counts=Counter(v['group'] for v in selected)
    for r in selected:
        count=Counter(r['targets'])
        for feature,target in zip(r['matrix'],r['targets'],strict=True):
            values.append(feature)
            labels.append(target)
            weights.append(.5/(count[target]*source_counts[r['group']]))
    assert selected and len(values)==len(labels)==len(weights)
    system=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,max_iter=300,tol=1e-9,solver='lbfgs'))
    system.fit(values,labels,logisticregression__sample_weight=weights)
    return system


def predictions(train,test):
    model=fit(train)
    learning=model.named_steps['logisticregression']
    evaluation=[]
    for r in test:
        choices=r['options']
        chosen=choices[int(np.argmax(model.decision_function(r['matrix'])))] if choices else None
        base=r['base'] if r['base']['eligible'] else None
        out=dict(id=r['id'],n=r['index'],grade=r['grade'],origin=r['origin'],side=r['side'],
            example_group=r['group'],extension=r['extension'],expected=r['expected'],
            prior=base['center'] if base else None, rank=chosen['center'] if chosen else None,
            positive_reachable=any(r['targets']))
        for name,value in (('base',base),('model',chosen)):
            out[name+'_in_band']=bench.inside(value,r['reference'])
            out[name+'_eligible']=bool(value)
        evaluation.append(out)
    weights=dict(features=list(FIELDS),coefficients=learning.coef_[0].tolist())
    return evaluation,weights


def main():
    original,_=bench.configure('development')
    supplement_file=OUT/'开发缺覆盖原注封存.json'
    supplement=read(supplement_file)
    checks={r['id']:r for r in bench.scope.load_split('development')}
    cases=[raw_case(row,r,r['grade']!='C') for row,r in original]
    expectations={'三轮有证':True,'验证不足':False,'归属仍争议':None}
    cases.extend(raw_case(checks[r['id']],r,expectations[r['structure_status']],True)
                 for r in supplement['explicit_readings'])
    groups=leakage_groups(cases)
    assert len(cases)==len(set(r['id'] for r in cases))==122
    outputs=[]
    weight_receipts=[]
    for n,(left,right) in enumerate(GroupKFold(n_splits=5).split(cases,groups=groups)):
        assert not set(groups[i] for i in left)&set(groups[i] for i in right)
        dr,tr=[cases[i] for i in left],[cases[i] for i in right]
        result,weights=predictions(dr,tr)
        outputs.extend(result)
        weight_receipts.append(dict(fold=n,weights=weights,n_train=len(dr),n_held=len(tr),
                                    held_sources=len({r['group'] for r in tr})))
    assert len(outputs)==len({r['id'] for r in outputs})==len(cases)
    scope=defaultdict(Counter)
    for r in outputs:
        for k in ('all',r['origin'],r['side'],'extension' if r['extension'] else 'primary'):
            exact=lambda which: r[which+'_in_band'] if r['expected'] else not r[which+'_eligible']
            scope[k].update(n=1,positive=r['expected'] is True,negative=r['expected'] is False,
                            reach=r['positive_reachable'],base_positive=r['expected'] is True and exact('base'),
                            model_positive=r['expected'] is True and exact('model'),
                            base_reject=r['expected'] is False and exact('base'),
                            model_reject=r['expected'] is False and exact('model'),
                            added=r['expected'] is not None and exact('model') and not exact('base'),
                            lost=r['expected'] is not None and exact('base') and not exact('model'))
    record=dict(splits=weight_receipts,n=len(outputs),summary=scope,forecasts=outputs,
                lock=sha(bench.LOCK),code=sha(Path(__file__).resolve()),extra_refs=sha(supplement_file))
    save_once(OUT/'development-同池来源隔离小排序.json',record)
    for k,v in scope.items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    main()

