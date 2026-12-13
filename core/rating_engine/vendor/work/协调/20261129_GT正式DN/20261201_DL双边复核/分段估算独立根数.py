"""Infer the current accepted price range before counting its closed candles."""
from collections import Counter
import json
import math

import numpy as np

from 重复低沿与有效上沿 import HERE
from 跳空前未重建收线 import current
from 本轮基线 import BASE,extra,expected,points,read
from 双缺口隔断 import recent


def prefix(values):
    return np.r_[0.,np.cumsum(values)]


def losses(values,unit):
    x=np.arange(len(values),dtype=float)
    s=prefix(values)
    sq=prefix(values**2)
    v=prefix(x*values)
    traveled=prefix(np.r_[0.,np.abs(np.diff(values))])
    price_axis=np.arange(len(values)+1)
    a=price_axis[:,None]
    b=price_axis[None,:]
    n=np.maximum(1,b-a)
    linear_range=np.maximum(1,n*(n*n-1)/12)
    xy=v[b]-v[a]-(a+b-1)*.5*(s[b]-s[a])
    sl=xy/linear_range
    square=np.maximum(0,sq[b]-sq[a]-(s[b]-s[a])**2/n)
    relative=(values[np.maximum(b-1,0)]-values[np.minimum(a,len(values)-1)])
    energy=np.maximum(unit,traveled[b]-traveled[np.minimum(a+1,len(values))])
    trend=(np.abs(relative)>=3*unit)&(np.abs(relative)/energy>=.35)&(sl*relative>0)
    flat=n*np.log1p(square/n/(unit*unit))
    modeled=np.maximum(0,square-xy**2/linear_range)
    tilted=n*np.log1p(modeled/n/(unit*unit))+math.log(len(values))
    use=trend & (tilted<flat)
    return np.where(use,tilted,flat),use,sl


def explain(bars,end):
    origin=max(0,end-155)
    raw=bars[origin:end+1]
    if len(raw)<90:
        return None
    body=np.array([(x['Open']+x['Close'])/2 for x in raw])
    spread=np.array([x['High']-x['Low'] for x in raw])
    unit=float(np.median(spread[-90:]))
    if unit<=0:
        return None
    body=(body-body[-1])/unit
    cost,drift,slope=losses(body,1.)
    n=len(body)
    guard=12
    best=np.full(n+1,np.inf)
    preceding=np.zeros(n+1,dtype=int)
    best[0]=-3*math.log(n)
    for b in range(guard,n+1):
        opts=best[:b-guard+1]+cost[:b-guard+1,b]+3*math.log(n)
        winner=int(np.argmin(opts))
        preceding[b]=winner
        best[b]=opts[winner]
    start=n
    intervals=[]
    while start>0:
        a=int(preceding[start])
        low,high=np.quantile(body[a:start],[.1,.9])
        intervals.append(dict(at=a,end=start-1,trend=bool(drift[a,start]),
                              drift=float(slope[a,start]*(start-a)), band=[float(low),float(high)]))
        start=a
    intervals.reverse()
    if len(intervals)<2 or intervals[-1]['trend']:
        return dict(early=origin,regime=intervals,unit=unit)
    cluster=intervals[-1]
    rlo,rhi=cluster['band']
    begin=cluster['at']
    for older in reversed(intervals[:-1]):
        a,b=older['band']
        shared=min(b,rhi)-max(a,rlo)
        if older['trend'] or shared<=0 or shared/max(1,min(b-a,rhi-rlo))<.5:
            break
        begin=older['at']
    return dict(early=origin+begin,regime=intervals,unit=unit)


def inputs():
    rows,base=current('development')
    for row in rows:
        k=row['id'];p=base[k]['prediction']
        t=next(x for x in row['reference']['cells'] if x['dim']=='dl')
        if points(p)!=expected(t)[:3]:
            continue
        actual=read(BASE/'development-实际结构'/f'{k}.json')
        if points(p)!=points(actual['live']):
            continue
        yield dict(id=k,role='development',symbol=row['dataset']['symbol'],dataset=row['dataset'],
                   end=actual['auto']['end'],truth=t['reference'],prior=p['grades']['dl'])
    for row in list(extra())+list(recent()):
        yield dict(id=row['id'],role=row['role'],symbol=row['symbol'],dataset=row['dataset'],
                   end=row['end'],truth=row['recorded'],prior=row['grade'])


def main():
    changes=[]
    scores=Counter()
    for row in inputs():
        q=explain(row['dataset']['bars'],row['end'])
        if q is None:
            continue
        tag=row['role']
        p=row['prior']
        truth=row['truth']
        guess='S' if row['end']-q['early']+1>=90 else 'C'
        scores[tag,'n']+=1
        scores[tag,'old']+=p==truth
        scores[tag,'new']+=guess==truth
        if guess!=p:
            scores[tag,'gain' if guess==truth else 'loss']+=1
            changes.append({k:row[k] for k in ('id','symbol','role','end','truth','prior')}|
                           dict(output=guess,witness=q))
    results={'/'.join(k):v for k,v in scores.items()}
    with (HERE/'区间与运行分段对照.json').open('x') as f:
        json.dump(dict(scores=results,changes=changes),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(results,flush=True)


if __name__=='__main__':
    main()
