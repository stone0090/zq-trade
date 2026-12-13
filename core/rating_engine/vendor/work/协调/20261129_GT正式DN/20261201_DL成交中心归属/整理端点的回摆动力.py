"""Ablate temporal mean reversion in ranking the earliest supportable DL start."""
from collections import Counter
import json
from pathlib import Path

import numpy as np
from sklearn.model_selection import GroupKFold

from 成交中心的留存 import HERE, sources, read
from 价格复现的起点排序 import PRIOR, logit_fit, score


def moves(x,d):
    # Pair actual observed price with later signed movement on a fixed
    # horizon. A negative covariance is evidence of restoring pressure.
    n=len(x)-d
    if n<6:
        return np.zeros(5,dtype=float)
    x0=x[:-d]
    change=x[d:]-x0
    price=x0-x0.mean()
    y=change-change.mean()
    xx=float(np.dot(price,price))
    yy=float(np.dot(y,y))
    xy=float(np.dot(price,y))
    coef=np.clip(xy/(xx+3),-1,1)
    residual=(y-coef*price)
    rounded=float(np.quantile(np.abs(residual),.8))
    return np.array([coef, xy/np.sqrt((xx+1)*(yy+1)), rounded,
                     np.mean(change), float(np.sqrt(np.mean(y*y)))],dtype=float)


def evidence(bars,end,side):
    if end<99 or side not in ('long','short'):
        return None
    p=np.asarray([[b[k] for k in ('Open','High','Low','Close')] for b in bars[:end+1]],dtype=float)
    o,h,l,c=p.T
    unit=float(np.median((h-l)[-90:]))
    if unit<=0:
        return None
    sign=1 if side=='long' else -1
    raw=sign*((o+c)*.5-c[-1])/unit
    paid=np.r_[raw[0],raw[1],np.median(np.lib.stride_tricks.sliding_window_view(raw,3),axis=1)]
    q=end-89
    grid=np.array(sorted({q, *range(0,end-11,4)}))
    feature=[]
    for a in grid:
        live=paid[a:]
        former=paid[max(0,a-25):a]
        first=live[:min(20,len(live))]
        local=live[-min(25,len(live)):]
        left=former if len(former)>=12 else paid[:12]
        prior=np.quantile(left,[.15,.5,.85])
        new=np.quantile(live,[.15,.5,.85])
        fresh=np.quantile(first,[.15,.5,.85])
        tail=np.quantile(local,[.15,.5,.85])
        width=max(.75,new[2]-new[0])
        stationary=np.asarray([np.mean(abs(actual-np.median(recent))<=width/2)
                               for actual,recent in ((left,live),(first,local),(local,first))])
        near_lo,near_hi=new[0],new[2]
        left_traded=np.mean((left>near_lo)&(left<near_hi))
        within=np.asarray([np.mean((z>near_lo)&(z<near_hi)) for z in np.array_split(live,3)])
        price=list(np.r_[(end-a+1)/90,np.log1p((end-a+1)/90),a==0,
                         prior/width,new/width,fresh/width,tail/width,
                         float(left_traded),within,stationary,
                         (new[1]-prior[1])/width,(tail[1]-fresh[1])/width,
                         min(prior[2],new[2])-max(prior[0],new[0])])
        # Estimate whether deviations from a region tend to unwind. Compare
        # successive phases and one longer horizon using the same price input.
        temporal=[]
        for lag in (2,5):
            before=moves(left,lag)
            mixed=moves(np.r_[left,live],lag)
            now=moves(live,lag)
            onset=moves(first,lag)
            last=moves(local,lag)
            temporal.extend(np.r_[before,now,onset,last,now-before,last-onset,
                                  now[2]-mixed[2],abs(last[1]-onset[1])])
        feature.append((price,temporal))
    base=np.asarray([x[0] for x in feature],dtype=float)
    dyn=np.asarray([x[1] for x in feature],dtype=float)
    assert np.isfinite(base).all() and np.isfinite(dyn).all()
    return grid,np.hstack((base,dyn)),base.shape[1]


def annotated():
    ref={r['id']:r for r in read(PRIOR/'同入口窗口覆盖.json')['rows']}
    for r in sources():
        if r['truth'] not in ('S','C'):
            continue
        ch=r['chart']
        x=evidence(ch['bars'],r['e'],r['entry'][1])
        if x is None:
            continue
        grid,values,count=x
        marker=ref.get(r['id'])
        if marker is not None:
            assert marker['e']==r['e'] and marker['truth']==r['truth']
        yield dict(id=r['id'],role=r['role'],prior=r['prior'],truth=r['truth'],grid=grid,x=values,
                   q=r['e']-89,group=ch['market']+'/'+ch['symbol'],market=ch['market'],size=count,
                   symbol=ch['symbol'],human=marker['human'] if marker is not None else None)


def folds(rows):
    train=[r for r in rows if r['role']=='development' and r['human'] is not None]
    dev=[r for r in rows if r['role']=='development']
    ext=[r for r in rows if r['role']!='development']
    groups=sorted({r['group'] for r in dev})
    for _,valid in GroupKFold(6).split(groups,groups=groups):
        excluded={groups[i] for i in valid}
        yield 'symbol',[r for r in train if r['group'] not in excluded],[r for r in dev if r['group'] in excluded]
    for market in sorted({r['market'] for r in dev}):
        yield 'market',[r for r in train if r['market']!=market],[r for r in dev if r['market']==market]
    exclude={r['group'] for r in ext}
    yield 'external',[r for r in train if r['group'] not in exclude],ext


def main():
    rows=list(annotated())
    counts=Counter()
    data=[]
    for split,fitting,tests in folds(rows):
        arms={'levels':slice(0,rows[0]['size']),'dynamics':slice(None)}
        fitted={name:logit_fit(fitting,cols) for name,cols in arms.items()}
        for r in tests:
            out={name:score(r,f) for name,f in fitted.items()}
            for arm,(at,ps) in out.items():
                k=f'{split}/{r["role"]}/{arm}'
                counts[k+'/n']+=1
                counts[k+'/map_match']+=int((at<=r['q'])==(r['truth']=='S'))
                counts[k+'/probability_match']+=int((ps>=.5)==(r['truth']=='S'))
                if r['human'] is not None:
                    counts[k+'/with_exact_start']+=1
                    counts[k+'/within_8']+=int(abs(at-r['human'])<=8)
                for t in (.8,.9):
                    branch='S' if ps>=t else 'C' if ps<=1-t else r['prior']
                    if branch!=r['prior']:
                        flag='gain' if branch==r['truth'] else 'loss'
                        counts[k+f'/{t}/{flag}']+=1
            data.append(dict(id=r['id'],role=r['role'],symbol=r['symbol'],split=split,truth=r['truth'],
                             prior=r['prior'],human=r['human'],q=r['q'],results=out))
    with (HERE/'整理端点回摆留出对照.json').open('x') as f:
        json.dump(dict(counts=counts,data=data),f,ensure_ascii=False,allow_nan=False,indent=2)
    for k,v in counts.items():
        if '/external/' in k or k.startswith('external/') or k.endswith(('/probability_match','/0.9/loss')):
            print(k,v,flush=True)


if __name__=='__main__':
    main()
