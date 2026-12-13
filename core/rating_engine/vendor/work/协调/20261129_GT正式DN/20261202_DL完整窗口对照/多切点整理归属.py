"""Learn when a specific bar joined the current balance from verified starts."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.spatial.distance import cdist
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.isotonic import IsotonicRegression

from 独立根数回归留出 import split
from 同段先后足长真实入参 import cases
from 新来源实际森林入参 import market_sources
from 窗口对照输入 import DOCUMENTED, source_rows
from v3_entry_events import measure_entry

HERE = Path(__file__).resolve().parent
OFFSETS = np.array((-24,-16,-8,0,8,16,24))
SIZES = (8,16,32)


def deviations(values, left, query, end, width):
    """Compare signed traded price and anchored returns across the queried cut."""
    pre=values[max(left,query-width+1):query+1]
    near=values[query+1:query+1+width]
    far=values[end-width+1:end+1]
    quantiles=(.1,.5,.9)
    p,n,f=(np.quantile(w,quantiles,axis=0) for w in (pre,near,far))
    gap=n[1]-p[1]
    drift=f[1]-p[1]
    between=n[1]-f[1]
    shared=np.maximum(0.,np.minimum(p[2],n[2])-np.maximum(p[0],n[0]))
    wider=np.maximum(np.maximum(p[2],n[2])-np.minimum(p[0],n[0]),1e-6)
    inside=np.mean((pre>=n[0])&(pre<=n[2]),axis=0)
    returned=np.mean((near>=p[0])&(near<=p[2]),axis=0)
    joint=np.column_stack((values[:,0],values[:,1]))
    x=joint[max(left,query-width+1):query+1]
    y=joint[query+1:query+1+width]
    z=joint[end-width+1:end+1]
    energy=(2*cdist(x,y).mean()-cdist(x,x).mean()-cdist(y,y).mean())
    late=(2*cdist(y,z).mean()-cdist(y,y).mean()-cdist(z,z).mean())
    q=joint[query:query+1]
    hits=cdist(q,joint[query+1:end+1])[0]<=1
    age=np.flatnonzero(hits)
    last_paid=float((age[-1]+1)/(end-query)) if len(age) else 0.
    return np.r_[gap,drift,between,shared/wider,inside,returned,f[2]-f[0],
                 energy,late,np.mean(hits),last_paid]


def probes(chart,point,start=None):
    at,side=point[:2]
    raw=chart['bars'][:at+1]
    end=at-int(measure_entry(raw,side)['proposal_bars'])
    q=end-89
    if q<0:
        return None
    left=max(0,q-72)
    o,h,l,c=np.array([[r[k] for k in ('Open','High','Low','Close')]
                         for r in raw[left:end+1]],dtype=float).T
    scale=max(float(np.median(h-l)),1e-8)
    order=1 if side=='long' else -1
    close=order*(c-c[-1])/scale
    mid=order*((o+c)/2-c[-1])/scale
    width=(h-l)/scale
    step=np.r_[0,np.diff(close)]
    values=np.round(np.column_stack((close,mid,np.log1p(width),step)),10)
    cuts=sorted({int(np.clip(q+i,0,end-32)) for i in OFFSETS})
    matrix=np.stack([np.concatenate([deviations(values,0,k-left,end-left,w) for w in SIZES])
                     for k in cuts])
    return dict(q=q,cuts=cuts,matrix=matrix,truths=None if start is None else [k>=start for k in cuts])


def datasets():
    dev,external,paired=[],[],[]
    for row in source_rows():
        if not row['qualified']:
            continue
        a,b=row['reference_window']
        d=probes(row['chart'],row['target'],a)
        if d is None or (b-a+1>=90)!=(row['expected']=='S'):
            continue
        if d['truths'][d['cuts'].index(d['q'])]!=(row['expected']=='S'):
            continue
        market=row['chart']['market']
        r=dict(id=row['id'],role=row['role'],symbol=row['symbol'],market=market,
               group=market+'/'+row['symbol'],grade=row['expected'],point=row['target'],
               actual_start=a,**d)
        (dev if r['role']=='development' else external).append(r)
    for r in market_sources():
        d=probes(r['chart'],r['point'])
        if d is None:
            continue
        external.append({k:r[k] for k in ('id','role','symbol','market','point')} |
                        dict(group=r['market']+'/'+r['symbol'],grade=r['truth'],actual_start=None,**d))
    for r in cases():
        a,b=r['same_structure']
        d=probes(r['chart'],r['point'],a)
        if d is None:
            continue
        paired.append({k:r[k] for k in ('id','role','symbol','market','point','length','source')} |
                      dict(group=r['market']+'/'+r['symbol'],grade=r['truth'],actual_start=a,**d))
    return dev,external,paired


def fit(rows,arm):
    if arm=='at_90':
        x=np.stack([r['matrix'][r['cuts'].index(r['q'])] for r in rows])
        y=np.array([r['grade']=='S' for r in rows])
        weights=np.ones(len(rows))
    else:
        x=np.concatenate([r['matrix'] for r in rows])
        y=np.concatenate([r['truths'] for r in rows])
        weights=np.concatenate([np.full(len(r['cuts']),1/len(r['cuts'])) for r in rows])
    return ExtraTreesClassifier(n_estimators=180,min_samples_leaf=5,max_features=.7,
                                class_weight='balanced',random_state=3001).fit(x,y,weights)


def score_all():
    train,external,pairs=datasets()
    prediction=[]
    counts=defaultdict(Counter)
    for bucket,held,skip in split(train,external):
        selected=[r for r in train if r['group'] not in skip]
        controls=[r for r in pairs if r['group'] in skip] if bucket.startswith('held-') else []
        assert not {r['group'] for r in selected} & {r['group'] for r in held+controls}
        for arm in ('at_90','multiple_cuts'):
            model=fit(selected,arm)
            comparison=defaultdict(dict)
            tally=counts[bucket+'/'+arm]
            for r in held+controls:
                raw=model.predict_proba(r['matrix'])[:,1]
                monotone=IsotonicRegression(y_min=0,y_max=1).fit_transform(r['cuts'],raw)
                estimate=float(monotone[r['cuts'].index(r['q'])])
                expected=r['grade']=='S'
                if 'source' in r:
                    comparison[r['source']][r['length']]=estimate
                    continue
                tally.update(n=1,correct=(estimate>=.5)==expected,
                         separate_cut=bool((raw[r['cuts'].index(r['q'])]>=.5)==expected))
                if r['actual_start'] is not None:
                    pred=next((x for x,p in zip(r['cuts'],monotone,strict=True) if p>=.5),r['cuts'][-1]+8)
                    true=int(np.clip(r['actual_start'],r['cuts'][0],r['cuts'][-1]+8))
                    tally.update(exact=1,absolute_error=abs(pred-true))
                prediction.append({k:r[k] for k in ('id','role','symbol','market','grade','point','q','actual_start','cuts')} |
                                  dict(bucket=bucket,arm=arm,estimate=estimate,monotone=monotone.tolist(),raw=raw.tolist()))
            for p in comparison.values():
                tally.update(pairs=1,chronological=p[78]<p[102],both=p[78]<.5<=p[102])
    output=HERE/'多个切点归属技术留出.json'
    with output.open('x') as f:
        json.dump(dict(scores=counts,result=prediction,dev=len(train),external=len(external),pairs=len(pairs),
                       inputs={str(p):sha256(p.read_bytes()).hexdigest()
                               for p in (Path(__file__),DOCUMENTED)}),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print({k:dict(v) for k,v in counts.items()},flush=True)


if __name__=='__main__':
    score_all()
