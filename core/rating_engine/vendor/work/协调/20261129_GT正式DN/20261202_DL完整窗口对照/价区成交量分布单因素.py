"""Measure a price-region change using observed volume per closed bar."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from 新旧均衡分段单因素 import origin,train
from 新来源实际森林入参 import market_sources
from 早期DL入力取证 import inputs
from 推进与真实归还 import samples
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent
NATIVE=HERE/'新来源早期真实输入.json'


def distribution(x,weights):
    if not np.sum(weights)>0:
        weights=np.ones(len(x))
    index=np.argsort(x)
    cumulative=np.cumsum(weights[index])
    scaled=(cumulative-weights[index]/2)/cumulative[-1]
    bounds=np.interp((.10,.25,.5,.75,.90),scaled,x[index])
    return bounds


def path(bars,side):
    end=len(bars)-1-int(measure_entry(bars,side)['proposal_bars'])
    q=end-89
    if q<0:
        raise ValueError('Need 90 closed bars in this study')
    values=np.asarray([[r[k] for k in ('Open','High','Low','Close','Volume')]
                         for r in bars[:end+1]],dtype=float)
    means=defaultdict(list)
    for v,b in zip(values[:,4],bars[:end+1],strict=True):
        if v>0:
            means[b['time'][11:16]].append(v)
    global_median=max(1.,np.median(values[values[:,4]>0,4]))
    day={k:np.median(v) for k,v in means.items()}
    relative=np.array([np.log1p(v/max(day.get(b['time'][11:16],global_median),1.))
                         for v,b in zip(values[:,4],bars[:end+1],strict=True)])
    base=max(q-30,0)
    start=q-base
    market=values[base:, :]
    o,h,l,c,_=market.T
    unit=max(float(np.median(h[start:]-l[start:])),1e-8)
    sign=1 if side=='long' else -1
    price=sign*((o+c)/2-(o[start]+c[start])/2)/unit
    weights=relative[base:]
    # Compare the same price facts with one vote per bar and with its
    # observed volume relative to similar times of day. This never assigns
    # volume to unknown levels within a bar.
    observed=[]
    for use in (np.ones(len(weights)),weights):
        lines=[]
        blocks=((0,start),(start,start+30),(start+30,start+60),(start+60,len(price)))
        for a,b in blocks:
            x=price[a:b]
            mass=use[a:b]
            if not len(x):
                x=price[start:start+1]
                mass=np.ones(1)
            if np.sum(mass)==0:
                mass=np.ones(len(x))
            bound=distribution(x,mass)
            proportion=[np.average(f,weights=mass) for f in (x<-1,np.abs(x)<=1,x>1)]
            lines.extend([*bound,*proportion])
        observed.append(np.asarray(lines))
    return tuple(observed)


def features():
    previous={r['id']:r for r in inputs()}
    measured={r['id']:r for r in json.loads(NATIVE.read_bytes())['rows']}
    for item in origin():
        market=previous[item['id']]
        a,d,_=market['point']
        alone,weighted=path(market['chart']['bars'][:a+1],d)
        yield item|{'plain':np.r_[item['extended'],alone],
                    'weighted':np.r_[item['extended'],weighted]}
    for item in market_sources():
        a,d=item['point']
        bars=item['chart']['bars'][:a+1]
        m=measured[item['id']]
        from 新旧均衡分段单因素 import features as regime
        work=np.r_[np.asarray(m['features'],dtype=np.float32),regime(bars,d)]
        alone,weighted=path(bars,d)
        yield {k:item[k] for k in ('id','symbol','market','role','truth')}|dict(
             prior=m['stage'],extended=work,plain=np.r_[work,alone],weighted=np.r_[work,weighted])


def main():
    rows=list(features())
    score=defaultdict(Counter)
    out=[]
    for cohort,fit,test in samples(rows):
        y=[r['truth']=='S' for r in fit]
        for arm in ('extended','plain','weighted'):
            heads=train(np.stack([r[arm] for r in fit]),y)
            array=np.stack([r[arm] for r in test])
            probabilities=[head.predict_proba(array)[:,1] for head in heads]
            c=score[cohort+'/'+arm]
            for row,p,q in zip(test,*probabilities,strict=True):
                a=row['truth']
                b=row['prior']
                g='S' if p+q>1 else 'C'
                switch='C' if b=='S' and max(p,q)<.1 else 'S' if b=='C' and min(p,q)>.9 else b
                c.update(n=1,direct=g==a,prior=b==a,guarded=switch==a,
                         gain=b!=a==switch,loss=b==a!=switch)
                out.append({k:row[k] for k in ('id','symbol','market','role','truth','prior')}|
                           dict(arm=arm,fold=cohort,prob=[float(p),float(q)],proposed=switch))
    with (HERE/'价区成交量分布留出.json').open('x') as f:
        json.dump(dict(counts=score,out=out,
                       input=sha256(NATIVE.read_bytes()).hexdigest(),
                       code=sha256(Path(__file__).read_bytes()).hexdigest()),f,
                  ensure_ascii=False,allow_nan=False,indent=2)
    for k,v in score.items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    main()
