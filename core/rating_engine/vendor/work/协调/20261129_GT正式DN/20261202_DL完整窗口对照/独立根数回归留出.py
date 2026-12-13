"""Fit actual annotated pre-launch duration without legacy letter grades."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.model_selection import GroupKFold

from 窗口对照输入 import DOCUMENTED,source_rows
from 形态输入单因素 import CAPTURE,read
from 同段先后足长真实入参 import cases
from 新旧均衡分段单因素 import features as regimes
from 新来源实际森林入参 import market_sources
from 价区成交量分布单因素 import path
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent
FRESH=HERE/'新来源早期真实输入.json'
PAIR=HERE/'同段先后足长真实输入对照.json'
FAMILIES=('counts','shape','shape_with_pairs')
COUNT_FIELDS=('v3_count','w32_count','w64_count','w96_count')


def describe(chart,point,names,values):
    assert len(names)==len(values)
    raw=dict(zip(names,values,strict=True))
    t,d=point[:2]
    bars=chart['bars'][:t+1]
    e=t-int(measure_entry(bars,d)['proposal_bars'])
    counts=[max(0.,raw[key]-((t-e) if key=='v3_count' else (t-e-1)))
            for key in COUNT_FIELDS]
    basic=np.log1p(counts)
    # Read only pre-launch causal price events for the additional input.
    stream=regimes(bars,d)
    region=path(bars,d)[1]
    matched=[v/t for v in counts]
    recorded=[raw[k]==t for k in COUNT_FIELDS]
    return dict(counts=basic,shape=np.r_[basic,matched,recorded,stream,region])


def observations():
    frozen={r['id']:r for r in read(CAPTURE)['rows']}
    for row in source_rows():
        if not row['qualified'] or row['id'] not in frozen:
            continue
        r=frozen[row['id']]
        if r['point']!=list(row['target']):
            continue
        a,b=row['reference_window']
        chart=row['chart']
        truth=b-a+1
        if (truth>=90)!=(row['expected']=='S'):
            continue
        r=dict(role=row['role'],point=row['target'],id=row['id'],symbol=chart['symbol'],
               market=chart['market'],count=truth,grade=row['expected'],prior=r['prior'],
               group=chart['market']+'/'+chart['symbol'],window=row['reference_window'])
        yield r|describe(chart,row['target'],frozen[row['id']]['feature_names'],
                         frozen[row['id']]['feature_values'])
    market={r['id']:r for r in read(FRESH)['rows']}
    for row in market_sources():
        traced=market[row['id']]
        yield {k:row[k] for k in ('id','role','symbol','market','point')}|dict(count=None,grade=row['truth'],prior=traced['stage'],
                 group=row['market']+'/'+row['symbol'],
                 **describe(row['chart'],row['point'],traced['keys'],traced['features']))


def matched_only():
    for row in cases():
        file=HERE/'同段足长先后入参'/(row['id']+'.json')
        base=read(file)
        yield {k:row[k] for k in ('id','symbol','market','role','point')}|dict(group=row['market']+'/'+row['symbol'],count=row['length'],
                 grade=row['truth'],prior=base['stage'],
                 **describe(row['chart'],row['point'],base['keys'],base['features']))


def split(development,external):
    groups=[r['group'] for r in development]
    for _,v in GroupKFold(5).split(development,groups=groups):
        yield 'held-symbol',[development[i] for i in v],{groups[i] for i in v}
    for market in sorted({r['market'] for r in development}):
        selected=[r for r in development if r['market']==market]
        yield 'held-market',selected,{r['group'] for r in selected}
    for role in sorted({r['role'] for r in external}):
        selected=[r for r in external if r['role']==role]
        yield 'external/'+role,selected,{r['group'] for r in selected}


def fit(train,extra,arm):
    key='counts' if arm=='counts' else 'shape'
    rows=train+(extra if arm=='shape_with_pairs' else [])
    x=np.stack([r[key] for r in rows])
    y=np.log1p([r['count'] for r in rows])
    weights=np.array([1.]*len(train)+[.5]*(len(rows)-len(train)))
    med=GradientBoostingRegressor(loss='huber',n_estimators=110,max_depth=2,
         min_samples_leaf=6,random_state=619).fit(x,y,sample_weight=weights)
    lower=GradientBoostingRegressor(loss='quantile',alpha=.10,n_estimators=90,max_depth=2,
         min_samples_leaf=6,random_state=731).fit(x,y,sample_weight=weights)
    upper=GradientBoostingRegressor(loss='quantile',alpha=.90,n_estimators=90,max_depth=2,
         min_samples_leaf=6,random_state=731).fit(x,y,sample_weight=weights)
    return key,(med,lower,upper)


def main():
    doc=list(observations())
    dev=[r for r in doc if r['role']=='development']
    out=[r for r in doc if r['role']!='development']
    derived=list(matched_only())
    ledger=[]
    scores=defaultdict(Counter)
    for group,test,held in split(dev,out):
        use=[r for r in dev if r['group'] not in held]
        pairs=[r for r in derived if r['group'] not in held]
        for arm in FAMILIES:
            key,models=fit(use,pairs,arm)
            z=np.stack([r[key] for r in test])
            values=np.stack([np.expm1(m.predict(z)) for m in models],axis=1)
            tally=scores[group+'/'+arm]
            for row,(center,left,right) in zip(test,values,strict=True):
                # Do not use an internally crossed uncertainty interval.
                valid=bool(left<=center<=right)
                enough=bool(center>=90)
                external='S' if valid and left>=90 else 'C' if valid and right<90 else None
                truth=row['grade']
                old=row['prior']
                tally.update(n=1,point=truth==('S' if enough else 'C'),
                    count_n=row['count'] is not None,known=external is not None,
                    justified=external==truth,withdrawn=not valid,
                    flip=external is not None and external!=old,
                    gain=external!=old and external==truth,
                    loss=external is not None and external!=truth==old)
                if row['count'] is not None:
                    err=abs(center-row['count'])
                    tally.update(close_within_12=bool(err<=12),absolute_error=float(err),
                               count_covered=valid and bool(left<=row['count']<=right))
                ledger.append({k:row[k] for k in ('id','role','symbol','market','prior','grade','count')}|
                    dict(fold=group,arm=arm,predicted=float(center),interval=[float(left),float(right)],
                         resolved=external,valid=bool(valid)))
    with (HERE/'独立根数回归留出.json').open('x') as f:
        json.dump(dict(scores=scores,ledger=ledger,train_n=len(dev),paired_n=len(derived),
                       source={str(p):sha256(p.read_bytes()).hexdigest()
                               for p in (Path(__file__),DOCUMENTED,CAPTURE,FRESH,PAIR)}),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    for k,v in scores.items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    main()
