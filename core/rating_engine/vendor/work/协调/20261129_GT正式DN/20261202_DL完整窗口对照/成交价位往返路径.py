"""Test recurrent paid-price paths separately from similar time-block envelopes."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from 新旧均衡分段单因素 import origin, features as regime_features, train
from 新来源实际森林入参 import market_sources
from 早期DL入力取证 import inputs
from 推进与真实归还 import samples
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent
NEW_INPUT=HERE/'新来源早期真实输入.json'


def paths(states,query):
    labels,idx=np.unique(states,return_inverse=True)
    n=len(labels)
    old=idx[query]
    edge=np.zeros((n,n),dtype=float)
    observed=idx[1:]!=idx[:-1]
    np.add.at(edge,(idx[:-1][observed],idx[1:][observed]),1)
    path=[]
    tail=idx[-32:]
    prior=idx[:query+1]
    recent=idx[query:]
    for allowed in (edge>0,(edge>0)&((edge.T>0)|(edge>=2))):
        _,group=connected_components(csr_matrix(allowed),directed=True,connection='strong')
        own=group[old]
        same=group==own
        shared=np.unique(prior[same[prior]])
        new_all=np.unique(recent[same[recent]])
        both=np.intersect1d(shared,new_all)
        survived=np.flatnonzero(same[recent])
        duration=survived[-1] if len(survived) else 0
        count=float(np.sum(edge[old,:]))
        path.extend((np.log1p(same.sum()),np.log1p(count),
              float(np.mean(same[prior])),float(np.mean(same[recent])),
              float(np.mean(same[tail])),float(same[idx[-1]]),
              float(duration/90),float(len(both)/max(1,same.sum()))))
    paid=(idx==old)
    visits=int(np.sum(paid & ~np.r_[False,paid[:-1]]))
    late_paid=np.flatnonzero(paid[query:])
    far=int(np.max(np.diff(late_paid),initial=0))
    return path+[np.log1p(visits),far/90,float((len(recent)-late_paid[-1])/90)]


def descriptors(bars,side):
    end=len(bars)-1-int(measure_entry(bars,side)['proposal_bars'])
    q=end-89
    begin=max(q-40,0)
    query=q-begin
    o,h,l,c=np.asarray([[b[k] for k in ('Open','High','Low','Close')]
                        for b in bars[begin:end+1]],dtype=float).T
    u=max(float(np.median((h-l)[query:])),1e-8)
    direction=1 if side=='long' else -1
    mid=(o+c)/2
    feats=[]
    for stream in (mid,c):
        z=direction*(stream-stream[query])/u
        for width in (1,2):
            for shift in (0,.5):
                # A price translation can move an exactly integral normalized
                # value by one floating-point ulp. Assign such ties once.
                levels=np.floor(np.round(z/width+shift,10))
                feats.extend(paths(levels,query))
    return np.asarray(feats)


def records():
    data={r['id']:r for r in inputs()}
    for row in origin():
        item=data[row['id']]
        a,d,_=item['point']
        f=descriptors(item['chart']['bars'][:a+1],d)
        yield row|dict(path=np.r_[row['extended'],f],structure=f)
    raw={r['id']:r for r in json.loads(NEW_INPUT.read_bytes())['rows']}
    for row in market_sources():
        a,d=row['point']
        bars=row['chart']['bars'][:a+1]
        known=raw[row['id']]
        e=np.r_[np.asarray(known['features'],dtype=np.float32),regime_features(bars,d)]
        f=descriptors(bars,d)
        yield {k:row[k] for k in ('id','role','symbol','market','truth')}|dict(
                          prior=known['stage'],extended=e,path=np.r_[e,f],structure=f)


def main():
    data=list(records())
    results=defaultdict(Counter)
    predictions=[]
    for label,fit,test in samples(data):
        target=[r['truth']=='S' for r in fit]
        for arm in ('extended','path','structure'):
            two=train(np.stack([r[arm] for r in fit]),target)
            x=np.stack([r[arm] for r in test])
            estimates=[h.predict_proba(x)[:,1] for h in two]
            acc=results[label+'/'+arm]
            for r,p,q in zip(test,*estimates,strict=True):
                g='S' if p+q>1 else 'C'
                old=r['prior']; y=r['truth']
                z='C' if old=='S' and max(p,q)<.1 else 'S' if old=='C' and min(p,q)>.9 else old
                acc.update(n=1,direct=g==y,old=old==y,guarded=z==y,gain=old!=y==z,loss=z!=y==old)
                predictions.append({k:r[k] for k in ('id','role','symbol','market','truth','prior')} |
                                   dict(fold=label,arm=arm,p=[float(p),float(q)],selected=z))
    with (HERE/'成交价位路径留出.json').open('x') as f:
        json.dump(dict(scores=results,predictions=predictions,
             input=sha256(NEW_INPUT.read_bytes()).hexdigest(),
             code=sha256(Path(__file__).read_bytes()).hexdigest()),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    for k,v in results.items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    main()
