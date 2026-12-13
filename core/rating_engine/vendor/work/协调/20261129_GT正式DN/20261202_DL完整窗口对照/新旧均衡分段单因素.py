"""Check whether two independent price equilibria better explain a boundary."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from 不同尺度回归价区 import classify, train
from 形态输入单因素 import CAPTURE, read
from 推进与真实归还 import samples
from 早期DL入力取证 import inputs
from v3_entry_events import measure_entry

HERE = Path(__file__).resolve().parent


def model_price(prices,q):
    previous=prices[:-1]
    delta=np.diff(prices)
    increments=np.vstack((previous,delta,previous**2,delta**2,previous*delta))
    sums=np.c_[np.zeros(5),np.cumsum(increments,axis=1)]
    size=len(delta)
    n=size
    def fit(a,b,stationary=True):
        r=b-a
        x,y,xx,yy,xy=sums[:,b]-sums[:,a]
        vx=max(xx-x*x/r,1e-8)
        cov=xy-x*y/r
        strength=np.clip(-cov/vx,0,1) if stationary else 0.
        err=yy-y*y/r+2*strength*cov+strength**2*vx
        drift=y/r
        mean=(x/r+drift/strength) if strength>=1/r else x/r
        return np.array((max(err,1e-8),strength,mean,drift))
    merge=fit(0,n)
    both=[]
    for t in range(16,n-15):
        first=fit(0,t)
        latter=fit(t,n)
        same_cost=float(n*np.log(merge[0]/n))
        segmented=float(n*np.log((first[0]+latter[0])/n)+2*np.log(n))
        previous_trend=float(n*np.log((fit(0,t,False)[0]+latter[0])/n)+np.log(n))
        both.append((t, min(segmented,previous_trend)-same_cost,
                     (previous_trend-segmented)/n,*latter[1:],
                      first[1],float(latter[2]-first[2])))
    rows=np.asarray(both)
    ended = rows[:,0]<q
    scores=[]
    for group in (rows[ended],rows[~ended]):
        if not len(group):
            scores.extend([0.]*7)
            continue
        best=group[int(np.argmin(group[:,1]))]
        t,cost,trend,strength,mean,drift,old_k,step=best.tolist()
        scores.extend(((t-q)/90,cost/n,trend,strength,
                       mean-prices[q],drift,step))
    if ended.any() and (~ended).any():
        dist=float(np.min(rows[~ended,1])-np.min(rows[ended,1]))/n
    else:
        dist=0.
    return [*scores,float(merge[1]),float(merge[2]-prices[q]),dist]


def features(bars,side):
    e=len(bars)-1-int(measure_entry(bars,side)['proposal_bars'])
    q=e-89
    direction=1 if side=='long' else -1
    start=max(0, q-48)
    o,h,l,c=np.asarray([[r[k] for k in ('Open','High','Low','Close')]
                        for r in bars[start:e+1]],dtype=float).T
    u=max(float(np.median(h-l)),1e-8)
    mid=(o+c)/2
    a=q-start
    return np.asarray([v for x in (mid,c) for v in model_price(direction*(x-x[a])/u,a)])


def origin():
    refs={r['id']:r for r in inputs()}
    for row in read(CAPTURE)['rows']:
        r=refs[row['id']]
        t,side,_=r['point']
        assert row['point']==list(r['point'])
        x=np.asarray(row['feature_values'],dtype=np.float32)
        y=features(r['chart']['bars'][:t+1],side)
        assert np.isfinite(y).all()
        yield {k:r[k] for k in ('id','symbol','market','role','truth','prior')} | dict(
                original=x,extended=np.r_[x,y],spans=y)


def main():
    dataset=list(origin())
    stats=defaultdict(Counter)
    records=[]
    for split,fit,test in samples(dataset):
        target=[r['truth']=='S' for r in fit]
        for arm in ('original','extended','spans'):
            heads=train(np.stack([r[arm] for r in fit]),target)
            matrix=np.stack([r[arm] for r in test])
            per_model=[head.predict_proba(matrix)[:,1] for head in heads]
            count=stats[split+'/'+arm]
            for r,a,b in zip(test,*per_model,strict=True):
                actual='S' if a+b>1 else 'C'
                chosen=classify(a,b,r['prior'])
                truth=r['truth']
                count['n']+=1
                count['direct']+=actual==truth
                count['old']+=r['prior']==truth
                count['guarded']+=chosen==truth
                count['gain']+=r['prior']!=truth==chosen
                count['loss']+=r['prior']==truth!=chosen
                records.append({k:r[k] for k in ('id','symbol','market','role','truth','prior')}|dict(
                    arm=arm,split=split,grade=chosen,direct=actual,prob=[float(a),float(b)]))
    with (HERE/'新旧均衡分段留出.json').open('x') as f:
        json.dump(dict(stats=stats,records=records,
                       code=sha256(Path(__file__).read_bytes()).hexdigest(),
                       inputs=sha256(CAPTURE.read_bytes()).hexdigest()),f,
                  ensure_ascii=False,allow_nan=False,indent=2)
    print({s:dict(v) for s,v in stats.items()},flush=True)


if __name__=='__main__':
    main()
