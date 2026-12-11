"""Test whether post-entry history explains end-of-chart attention, never a past grade."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read, save, LABELS
from v5_release_eligibility import facts


def evidence(bars,at,side,band_center=None):
    before=bars[:at+1];post=bars[at:]
    sign=1 if side=='long' else -1
    prior=bars[max(at-100,0):at]
    h,l=(sign*np.array([r[k] for r in prior]) for k in (('High','Low') if sign==1 else ('Low','High')))
    unit=max(float(np.median(h-l)),1e-8)
    level=float(np.quantile(h,.90));width=max(float(level-np.quantile(l,.1)),unit)
    if band_center is not None:
        level=sign*float(band_center)
    h,l,c=(np.array([sign*r[k]-level for r in post])/width for k in
            (('High','Low','Close') if sign==1 else ('Low','High','Close')))
    near=np.flatnonzero((l<=unit/width*.4)&(h>=-unit/width*.4))
    going=np.flatnonzero(c>unit/width)
    first=int(going[0]) if len(going) else len(post)
    retests=near[near>first]
    idx=int(retests[-1]) if len(retests) else 0
    state=[np.log1p(len(post)-1),c[-1],max(h),min(l),max(h)-c[-1],c[-1]-min(l),
           np.mean(c<0),np.mean(c>unit/width),len(near)/len(c),len(retests)>0,
           (len(post)-idx)/len(post),c[-1]-c[idx],np.ptp(c[-6:]),np.std(c[-12:]),
           np.median(h[-4:]-l[-4:])/(unit/width),np.mean(c[-4:]),c[-1]-np.max(c[-12:])]
    return [*facts(before,side),*state]


def scorer(examples):
    target=[y for _,y in examples]
    m=make_pipeline(StandardScaler(),LogisticRegression(C=.07,max_iter=500))
    m.fit([x for x,_ in examples],target)
    return m


def run(source,study,base,out):
    manifest=read(study/'manifest.json');ds=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');clock={c['n']:c for c in cells if c['dim']=='dl'}
    events=read(study/'learned-events.json');data={}
    for r in manifest:
        n=r['n'];bars=ds[str(n)]['bars'];ref=clock[n];rec=read(base/'predictions'/f'{n:03}.json')
        origin=rec['origins']['old'];obs=rec['scores'][f'{origin[0]}_{origin[1]}']['control']['grades']
        gold=read(source/f'{n:03}_逐维精读.json')
        # The label controls diagnostic membership only.
        blane=gold['dl_grade']=='S' and all(gold[k] in ('S','A','B') for k in ('pt_grade','lk_grade')) and 'B' in (gold['pt_grade'],gold['lk_grade'])
        allowed=(obs['dl']=='S' and all(obs[d] in ('A','B','S') for d in ('pt','lk')) and obs['sf'] in ('1st','2nd'))
        v3=read(study/'baseline'/f'{n:03}.json')['horizon']
        data[n]=dict(given=evidence(bars,ref['at'],ref['side']),auto=evidence(bars,origin[0],origin[1]),gated=allowed,base=v3,blane=blane)
    no,week,two=LABELS['other'],LABELS['week'],LABELS['fortnight'];results=[];totals=defaultdict(Counter)
    for path in (study/'profiles-visits').glob('*.json'):
        train=set(read(path)['train_clusters']);tr=[r for r in manifest if r['cluster'] in train and r['split']=='development']
        attention=scorer([(data[r['n']]['given'],r['group']!=no) for r in tr])
        maturity=scorer([(data[r['n']]['given'],r['group']==two) for r in tr if r['group'] in (week,two)])
        bmodel=scorer([(data[r['n']]['given'],r['group']!=no) for r in tr if data[r['n']]['blane']])
        for r in manifest:
            n=r['n'];x=data[n]
            if events[str(n)]['profile']!=path.stem:continue
            assert r['cluster'] not in train
            outputs={}
            for when in ('given','auto'):
                ft=[x[when]];keep=bool(attention.predict(ft)[0]);grade=two if maturity.predict(ft)[0] else week
                outputs[when]=grade if keep else no
                if x['blane']:
                    bp=bool(bmodel.predict(ft)[0]);truth=r['group']!=no
                    totals[when+'_B'][f'{truth}-{bp}']+=1
            outputs['guarded']=outputs['auto'] if x['gated'] else x['base']
            for arm,pred in outputs.items():
                totals[arm]['hits']+=pred==r['group']
                totals[arm]['false_watch']+=pred!=no and r['group']==no
                totals[arm]['missed_watch']+=pred==no and r['group']!=no
                totals[arm][r['group']+' → '+pred]+=1
            results.append(dict(n=n,sha=r['sha'],profile=path.stem,outputs=outputs))
    assert len(results)==len(manifest)
    save(out/'report.json',dict(predictions=results,report=totals))
    print({k:{f:v for f,v in c.items() if '→' not in f} for k,c in totals.items()},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('source','study','base','out'):p.add_argument(arg,type=Path)
    a=p.parse_args();run(a.source,a.study,a.base,a.out)
