"""Separate age from ownership with actual 90-bar equal-price before/after pairs."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.model_selection import GroupKFold

HERE=Path(__file__).resolve().parent
for part in ('原始门禁取证','起点配对','同入口窗'):
    sys.path.insert(0,str(HERE.parent/('20261201_DL'+part)))
from 起点前后配对 import arithmetic,geometry,method
from 实价否决链追踪 import sources_with_fixed_reference,read


def side_cycles(matrix,end):
    q=end-89
    o,h,l,c=matrix[max(0,q-36):end+1].T
    anchor=min(q,36)
    u=float(np.median((h-l)[anchor:]))
    assert u>0
    z=(o+c)/2
    z=(z-z[anchor])/u
    close=(c-c[anchor])/u
    values=[]
    for radius in (.5,1.,2.):
        inside=(np.abs(z)<=radius)&(np.abs(close)<=radius)
        changes=np.flatnonzero(np.diff(np.r_[False,inside,False]))
        visits=[(a,b) for a,b in zip(changes[::2],changes[1::2],strict=True) if b-a>=2]
        before=[(a,b) for a,b in visits if b<=anchor]
        after=[(a,b) for a,b in visits if b>anchor]
        departures=[]
        for (a,b),(t,e) in zip(after,after[1:]):
            del a,e
            if t-b<2:
                continue
            path=z[b:t]
            move=max(np.max(path),-np.min(path))
            if move<radius+1.:
                continue
            side=1 if np.max(path)>-np.min(path) else -1
            departures.append((b,t,side,move))
        d=len(departures)
        ends=[x[1] for x in departures]
        first=ends[0]-anchor if d else 90
        last=ends[-1]-anchor if d else 0
        alone=np.mean(inside[anchor:])
        older=z[max(0,anchor-20):anchor]
        ordered=np.array_split(older,3)
        lift=np.array([np.median(v) for v in ordered])
        depths=[float((z[x[0]:x[1]].max()-z[x[0]:x[1]].min())) for x in departures]
        values.extend([alone,np.mean(inside[:anchor]),len(before),len(after),d,
            sum(d1[2]!=d2[2] for d1,d2 in zip(departures,departures[1:])),
            len({x[2] for x in departures}),first/90.,last/90.,
            max((x[1]-x[0] for x in departures),default=0)/90.,
            min(depths,default=0.),max(depths,default=0.),*lift,
            float(np.mean(np.abs(z[anchor:]-close[anchor:])<=radius))])
    return np.asarray(values,dtype=float)


def feature(matrix,end):
    x=geometry(matrix,end-89,end)
    if x is None:
        return None
    # geometry[0] is elapsed age. Here every example uses exactly 90
    # available candles to the right, and that constant is excluded.
    return np.r_[x[1:],side_cycles(matrix,end)]


def price_context(m,end):
    q=end-89
    o,h,l,c=m[max(0,q-36):end+1].T
    i=min(36,q)
    vol=float(np.median((h-l)[i:]))
    center=(o+c)/2
    # Same chart comparable level, shape of near moves and candle spread.
    return (center[i],float(np.median(center[i+1:i+7])-np.median(center[i-6:i])),vol)


def base_row(r):
    ds=r['chart']
    group=ds['market']+'/'+ds['symbol']
    return dict(role=r['role'],id=r['id'],truth=r['truth'],prior=r['prior'],
                group=group,market=ds['market'],symbol=ds['symbol'])


def external():
    last=HERE.parent/'20261201_DL原始门禁取证'
    sample=last/'新往返补证裸图输入.json'
    reference=read(last/'新往返补证人工冻结.json')['ref']
    receipts={v['symbol']:v for v in read(last/'新往返补证原行情冷算.json')['docs']}
    for r in read(sample):
        sha=r['prefix']['sha256']
        true=reference[sha]
        if true is None or not receipts[r['symbol']]['aligned']:
            continue
        yield dict(id=sha,role='fresh-guard',chart=r['prefix']['dataset'],
                   e=r['end'],entry=(r['at'],r['side'],sha),prior=receipts[r['symbol']]['before'],truth=true)


def corpus():
    annotation={r['id']:r for r in read(HERE.parent/'20261201_DL同入口窗'/'同入口窗口覆盖.json')['rows']
                if r['role']=='development'}
    actual,all_cuts,matched=[],[],[]
    for r in [*sources_with_fixed_reference(),*external()]:
        if r['truth'] not in ('C','S'):
            continue
        chart=r['chart']
        matrix=arithmetic(chart['bars'],r['entry'][1])
        e=r['e']; truth=r['truth']
        f=feature(matrix,e)
        if f is None:
            continue
        keep=base_row(r)
        actual.append(dict(**keep,X=f,y=truth=='S',weight='actual'))
        a=annotation.get(r['id']) if r['role']=='development' else None
        if a is None:
            continue
        assert a['truth']==truth and a['e']==e
        t=a['human']
        cut={}
        for side in (-1,1):
            branch=[]
            # Both hypothetical crops lie within the observed setup at
            # their right endpoint. The exact annotation is never a feature.
            for shift in (4,8,12,16,20):
                q=t+side*shift
                phase_end=q+89
                if not 0<=q<phase_end<=e-3:
                    continue
                xf=feature(matrix,phase_end)
                if xf is None:
                    continue
                branch.append((q,price_context(matrix,phase_end),
                               dict(**keep,X=xf,y=side==1,weight='crop',q=q)))
            cut[side]=branch
        all_cuts.extend(row[2] for group in cut.values() for row in group)
        match=[]
        for (qa,a,a_row) in cut[-1]:
            for (qb,b,b_row) in cut[1]:
                prior_move,q_move,vol=a
                next_move,next_q,next_vol=b
                scale=max(vol,next_vol)
                d=abs(prior_move-next_move)/scale+.25*abs(q_move-next_q)/scale
                if abs(prior_move-next_move)<=2*scale:
                    match.append((d,qa,qb,a_row,b_row))
        taken=set()
        for d,qa,qb,a0,b0 in sorted(match,key=lambda r:r[:3]):
            if qa in taken or qb in taken:
                continue
            taken.update((qa,qb))
            matched.extend([a0,b0])
            if len(taken)==4:
                break
    return actual,all_cuts,matched


def folds(actual):
    train=[r for r in actual if r['role']=='development']
    outs=[r for r in actual if r['role']!='development']
    by=sorted({r['group'] for r in train})
    for _,idx in GroupKFold(6).split(by,groups=by):
        ex={by[k] for k in idx}
        yield 'symbol',ex,[r for r in train if r['group'] in ex]
    for market in sorted({r['market'] for r in train}):
        ex={r['group'] for r in train if r['market']==market}
        yield 'market',ex,[r for r in train if r['group'] in ex]
    yield 'external',{r['group'] for r in outs},outs


def evaluate():
    actual,crops,matched=corpus()
    train=[r for r in actual if r['role']=='development']
    print('data',len(train),len(crops),len(matched),len({x['group'] for x in matched}),flush=True)
    report=Counter()
    rows=[]
    for scheme,excluded,tests in folds(actual):
        for name,extra in (('direct',[]),('all_crops',crops),('same_price_pairs',matched)):
            fit=[r for r in train+extra if r['group'] not in excluded]
            weights=Counter((r['group'],r['weight']) for r in fit)
            w=[(1. if r['weight']=='actual' else .5)/weights[r['group'],r['weight']] for r in fit]
            x=np.stack([r['X'] for r in fit])
            y=[r['y'] for r in fit]
            x1=np.stack([r['X'] for r in tests])
            models=[method(k).fit(x,y,sample_weight=w) for k in ('extra-trees','hist')]
            p=np.stack([m.predict_proba(x1)[:,1] for m in models],axis=1)
            for r,prob in zip(tests,p,strict=True):
                k='/'.join((scheme,name,r['role']))
                report[k+'/n']+=1
                report[k+'/unfiltered']+=(float(prob.mean())>=.5)==r['y']
                for cut in (.8,.9,.95):
                    trial='S' if min(prob)>=cut else 'C' if max(prob)<=1-cut else r['prior']
                    if trial!=r['prior']:
                        key='gain' if trial==r['truth'] else 'loss'
                        report[f'{k}/{cut}/{r["prior"]}>{trial}/{key}']+=1
                rows.append({k:r[k] for k in ('role','id','symbol','prior','truth')}|
                            dict(split=scheme,arm=name,heads=prob.tolist()))
    meta=dict(loaded_training=len(train),all_crops=len(crops),matched=len(matched),counts=dict(report),rows=rows)
    with (HERE/'同价定长初判留出.json').open('x') as f:
        json.dump(meta,f,ensure_ascii=False,allow_nan=False,indent=2)
    for k,v in report.items():
        if 'development' in k or k.startswith('external/'):
            print(k,v,flush=True)


if __name__=='__main__':
    evaluate()
