"""Rank the start of the current adjustment using within-chart price recurrence."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import median_filter
from scipy.optimize import minimize
from scipy.special import softmax
from sklearn.model_selection import GroupKFold

HERE=Path(__file__).resolve().parent
PAIR=HERE.parent/'20261201_DL主窗与判级'
sys.path.insert(0,str(PAIR))
from 否决价区分离预检 import (PRIOR,read,from_development,from_supplementary)


def basic(x):
    d=np.diff(x)
    move=float(x[-1]-x[0])
    travel=float(np.sum(np.abs(d)))
    return (move,move/max(travel,1.),float(np.std(x)),travel/max(len(d),1))


def block(aff,a,b):
    matches=aff[a,b]
    # Separate maxima from typical matches. One wick-like intersection
    # and broad reoccupation of the former traded prices are different.
    best=np.max(matches,axis=1)
    return float(np.mean(matches)),float(np.mean(best)),float(np.quantile(best,.25))


def cohort_features(bars,end,side):
    matrix=np.asarray([[v[k] for k in ('Open','High','Low','Close')]
                       for v in bars[:end+1]],dtype=np.float64)
    o,h,l,c=matrix.T
    unit=float(np.median((h-l)[-90:]))
    if end<97 or unit<=0:
        return None
    g=1 if side=='long' else -1
    price=g*((o+c)/2-c[-1])/unit
    close=g*(c-c[-1])/unit
    paid=median_filter(price,size=5,mode='nearest')
    # Block-level resemblance distinguishes a genuine revisit of traded
    # prices from a single intersection between two separate moves.
    p=paid[:,None]
    affinity=np.exp(-np.abs(p-p.T))
    grid=sorted({0, *range(4,end-9,4),end-89})
    values=[]
    for left in grid:
        before=slice(max(0,left-22),left) if left else slice(0,1)
        current=slice(left,left+min(18,end-left+1))
        late_slice=slice(max(left+1,end-25),end+1)
        segments=np.linspace(left,end+1,5,dtype=int)
        midpoint=segments[2]
        first=slice(segments[0],segments[1])
        early_later=slice(segments[1],segments[2])
        middle=slice(midpoint,segments[3])
        late=slice(segments[3],segments[4])
        paid_phase=paid[left:end+1]
        high=paid_phase.max()
        low=paid_phase.min()
        qlo,qhi=np.quantile(paid_phase,[.25,.75])
        settled=paid[late_slice]
        pop=[np.mean(paid[s]<qlo) for s in (first,early_later,middle,late)]
        scalp=[np.mean(paid[s]>qhi) for s in (first,early_later,middle,late)]
        age=(end-left+1)/90.
        values.append([
            age,np.log1p(age),float(left==0),
            *basic(paid[before]),*basic(paid[current]),*basic(paid_phase),
            *block(affinity,before,late_slice), *block(affinity,current,late_slice),
            *block(affinity,before,middle), *block(affinity,current,middle),
            *block(affinity,first,middle),*block(affinity,first,late),
            *block(affinity,early_later,late),*block(affinity,middle,late),
            *block(affinity,before,current),
            float((paid[left]-np.median(settled))),float((price[left]-close[left])),
            float(np.mean(np.abs(close[left:end+1]-price[left:end+1]))),
            float((high-low)/max(1.0,qhi-qlo)),*pop,*scalp,
            float(np.mean(np.max(affinity[first,midpoint:end+1],axis=1))),
        ])
    return np.array(grid,dtype=int),np.array(values,dtype=float)


def inputs():
    registered={r['id']:r for r in read(PRIOR/'同入口窗口覆盖.json')['rows']}
    for raw in [*from_development(),*from_supplementary()]:
        if raw['truth'] is None:
            continue
        dataset=raw['chart']
        end=raw['e']
        obs=cohort_features(dataset['bars'],end,raw['entry'][1])
        if obs is None:
            continue
        grid,x=obs
        annotate=registered.get(raw['id'])
        human=None if annotate is None else annotate['human']
        if annotate is not None:
            assert annotate['e']==end and annotate['truth']==raw['truth']
        # Labels must come from the earlier independent window recording.
        # No artificial label is inferred from the current rating.
        yield {k:raw[k] for k in ('id','role','entry','prior','truth')}|dict(
            group=dataset['market']+'/'+dataset['symbol'],market=dataset['market'],
            q=end-89,grid=grid,x=x,human=human)


def logit_fit(rows,cols):
    xx=[r['x'][:,cols] for r in rows]
    center=np.mean(np.concatenate(xx),axis=0)
    dev=np.std(np.concatenate(xx),axis=0)
    dev=np.where(dev>1e-8,dev,1.)
    x=[np.clip((m-center)/dev,-6,6) for m in xx]
    labels=[]
    for r in rows:
        delta=np.abs(r['grid']-r['human'])
        side=(r['grid']<=r['q'])==(r['truth']=='S')
        # The available start is usually precise to a few K lines.
        # Assign mass to neighboring points without crossing the independently
        # annotated 90-bar decision.
        weights=np.where(side,np.exp(-delta/4.),0.)
        weights/=weights.sum()
        labels.append(weights)
    weight=Counter(r['group'] for r in rows)
    w=np.array([1/weight[r['group']] for r in rows])
    w/=w.sum()
    boundaries=np.cumsum([0]+[len(m) for m in x])
    values=np.concatenate(x)
    expected=np.concatenate(labels)
    rowweights=np.repeat(w,np.diff(boundaries))
    offset=boundaries[:-1]
    reg=.055

    def loss(coef):
        z=values@coef
        peak=np.maximum.reduceat(z,offset)
        raw=np.exp(z-np.repeat(peak,np.diff(boundaries)))
        normal=np.add.reduceat(raw,offset)
        pred=raw/np.repeat(normal,np.diff(boundaries))
        value=np.dot(w,peak+np.log(normal))-np.dot(rowweights*expected,z)+reg*np.dot(coef,coef)/2
        grad=values.T@(rowweights*(pred-expected))+reg*coef
        return value,grad

    fit=minimize(loss,np.zeros(values.shape[1]),jac=True,method='L-BFGS-B',options={'maxiter':300})
    if not fit.success:
        raise RuntimeError(fit.message)
    return cols,center,dev,fit.x


def score(row,model):
    cols,center,dev,coef=model
    x=np.clip((row['x'][:,cols]-center)/dev,-6,6)
    p=softmax(x@coef)
    return int(row['grid'][np.argmax(p)]),float(p[row['grid']<=row['q']].sum())


def run():
    rows=list(inputs())
    train=[r for r in rows if r['role']=='development' and r['human'] is not None]
    external=[r for r in rows if r['role']!='development']
    market_folds=[]
    for k in sorted({r['market'] for r in train}):
        market_folds.append(([r for r in train if r['market']!=k],[r for r in rows if r['market']==k]))
    groups=sorted({r['group'] for r in rows})
    symbol_folds=[]
    for _,ix in GroupKFold(6).split(groups,groups=groups):
        held={groups[i] for i in ix}
        symbol_folds.append(([r for r in train if r['group'] not in held],[r for r in rows if r['group'] in held]))
    n=Counter()
    records=[]
    for purpose,folds in (('market',market_folds),('symbol',symbol_folds),('supplementary',[(train,external)])):
        for fitted,tests in folds:
            for name,cols in (('elapsed',slice(0,3)),('recurrence',slice(None))):
                model=logit_fit(fitted,cols)
                for r in tests:
                    selected,p=score(r,model)
                    k='/'.join((purpose,name,r['role']))
                    n[k+'/n']+=1
                    n[k+'/base']+=r['truth']==r['prior']
                    n[k+'/predicted_age']+=(selected<=r['q'])==(r['truth']=='S')
                    n[k+'/posterior_age']+=(p>=.5)==(r['truth']=='S')
                    if r['human'] is not None:
                        n[k+'/within_8']+=abs(r['human']-selected)<=8
                    for threshold in (.8,.9,.95):
                        grade='S' if p>=threshold else 'C' if p<=1-threshold else r['prior']
                        if grade!=r['prior']:
                            kind='gain' if grade==r['truth'] else 'loss'
                            n[k+f'/{threshold}/{kind}']+=1
                    records.append({j:r[j] for j in ('id','role','prior','truth','human','q')}|
                                   dict(purpose=purpose,arm=name,start=selected,long=p))
    out=dict(training_windows=len(train),scored=len(rows),counts=dict(n),rows=records)
    with (HERE/'价位复现留出对照.json').open('x') as f:
        json.dump(out,f,ensure_ascii=False,indent=2,allow_nan=False)
    for key,v in n.items():
        if key.startswith(('supplementary/recurrence', 'symbol/recurrence/development',
                           'market/recurrence/development')):
            print(key,v,flush=True)


if __name__=='__main__':
    run()
