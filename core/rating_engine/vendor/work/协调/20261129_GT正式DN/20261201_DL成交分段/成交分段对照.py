"""Test whether stable chronological price distributions distinguish a return from a new range."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / '20261201_DL同价正反初判'
sys.path.insert(0, str(PREVIOUS))
from 同价配对的九十根初判 import arithmetic, feature, folds, method, read, sources_with_fixed_reference, external


def partition(matrix,end):
    q=end-89
    left=q-24
    if left<0:
        return None
    o,h,l,c=matrix[left:end+1].T
    unit=float(np.median((h-l)[24:]))
    if unit<=0:
        return None
    price=np.column_stack(((o+c)/2,c))
    price=(price-price[24])/unit
    diff=price[:,None,:]-price[None,:,:]
    squared=np.mean(diff*diff,axis=2)
    n=len(price)
    seq=np.arange(n+1)
    width=seq[None,:]-seq[:,None]
    good=width>=7
    store=[]
    for bandwidth in (1.5,4.0):
        kernel=np.exp(-squared/(2*bandwidth**2))
        prefix=np.pad(kernel,((1,0),(1,0))).cumsum(0).cumsum(1)
        diagonal=prefix.diagonal()
        span=diagonal[None,:]+diagonal[:,None]-prefix-prefix.T
        cost=width-span/np.maximum(1,width)
        cost[~good]=np.inf
        for penalty in (3.,6.,10.):
            best=np.full(n+1,np.inf)
            previous=np.full(n+1,-1,dtype=int)
            best[0]=0.
            for t in range(7,n+1):
                score=best[:t]+cost[:t,t]+penalty
                s=int(np.argmin(score))
                best[t]=score[s]
                previous[t]=s
            boundaries=[n]
            while boundaries[-1]:
                boundaries.append(int(previous[boundaries[-1]]))
            boundaries.reverse()
            i=int(np.searchsorted(boundaries,24,side='right')-1)
            last=len(boundaries)-2
            a,b=boundaries[i:i+2]
            tail=boundaries[last]
            means=[float(kernel[a:b,s:t].mean()) for s,t in zip(boundaries,boundaries[1:])]
            early_median=np.median(price[a:b],axis=0)
            late_median=np.median(price[tail:],axis=0)
            early_range=np.quantile(price[a:b,0],[.15,.85])
            late_range=np.quantile(price[tail:,0],[.15,.85])
            gap=max(early_range[0],late_range[0])-min(early_range[1],late_range[1])
            store.extend([float(tail-24)/90, float(b-24)/90, (last-i)/8.,
                          means[-1],min(means[i:]),*list(late_median-early_median),
                          float(gap), float(kernel[a:b,a:b].mean()-means[-1]),
                          float(kernel[tail:,tail:].mean()-means[-1])])
    return np.asarray(store)


def rows():
    for r in [*sources_with_fixed_reference(),*external()]:
        if r['truth'] not in ('C','S'):
            continue
        chart=r['chart']
        end=r['e']
        mat=arithmetic(chart['bars'],r['entry'][1])
        a=feature(mat,end)
        b=partition(mat,end)
        if a is not None and b is not None:
            yield dict(id=r['id'],role=r['role'],symbol=chart['symbol'],market=chart['market'],
                       group=chart['market']+'/'+chart['symbol'],truth=r['truth'],
                       prior=r['prior'],a=a,b=np.r_[a,b],y=r['truth']=='S')
    fresh={r['symbol']:r for r in read(PREVIOUS/'新分歧全行情冷算.json')['docs']}
    labels=read(PREVIOUS/'新分歧人工冻结.json')['ref']
    for r in read(PREVIOUS/'新分歧裸图输入.json'):
        sym=r['symbol']
        assert fresh[sym]['aligned']
        market=r['market']
        digest=r['prefix']['sha256']
        mat=arithmetic(r['prefix']['dataset']['bars'],r['side'])
        a=feature(mat,r['end'])
        b=partition(mat,r['end'])
        yield dict(id=digest,role='new_external',symbol=sym,market=market,group=market+'/'+sym,
                   truth=labels[digest],prior=fresh[sym]['before'],a=a,b=np.r_[a,b],
                   y=labels[digest]=='S')


def run():
    actual=list(rows())
    train=[r for r in actual if r['role']=='development']
    assert len(train)==185
    counts=Counter()
    audit=[]
    for scheme,blocked,trials in folds(actual):
        pool=[r for r in train if r['group'] not in blocked]
        count=Counter(r['group'] for r in pool)
        w=[1/count[r['group']] for r in pool]
        y=[r['y'] for r in pool]
        for key in ('a','b'):
            x=np.stack([r[key] for r in pool])
            t=np.stack([r[key] for r in trials])
            heads=[method(k).fit(x,y,sample_weight=w) for k in ('extra-trees','hist')]
            p=np.stack([model.predict_proba(t)[:,1] for model in heads],axis=1)
            for r,v in zip(trials,p,strict=True):
                label=(scheme,key,r['role'])
                counts[label+('n',)]+=1
                counts[label+('hit',)]+=bool(v.mean()>=.5)==r['y']
                for threshold in (.80,.90):
                    grade='S' if v.min()>=threshold else 'C' if 1-v.max()>=threshold else r['prior']
                    if grade!=r['prior']:
                        result='gain' if grade==r['truth'] else 'loss'
                        counts[label+(str(threshold),r['prior']+'>'+grade,result)]+=1
                audit.append({k:r[k] for k in ('id','role','symbol','market','prior','truth')}|
                             dict(scheme=scheme,arm=key,score=v.tolist()))
    report={'counts':{'/'.join(key):v for key,v in counts.items()},'rows':audit,
            'source_sha':sha256(Path(__file__).read_bytes()).hexdigest()}
    with (HERE/'成交分段留出对照.json').open('x') as handle:
        json.dump(report,handle,indent=2,allow_nan=False)
    for k,v in report['counts'].items():
        print(k,v,flush=True)


if __name__=='__main__':
    run()
