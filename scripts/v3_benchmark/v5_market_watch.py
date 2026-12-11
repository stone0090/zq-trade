"""Test diagram-level follow-up using identical automatic views at train and test."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,read,save,fingerprint
from v3_candidate_replay import select_event
from v5_parent_trial import locate

NONE=LABELS['other']


def measurements(bars, at, side):
    sign=1 if side=='long' else -1
    h,l,c=(np.array([sign*r[k] for r in bars]) for k in
           (('High','Low','Close') if sign==1 else ('Low','High','Close')))
    hist=slice(max(0,at-90),at)
    unit=max(float(np.median(h[hist]-l[hist])),1e-8)
    edge=np.quantile(h[hist],.9)
    width=max(edge-np.quantile(l[hist],.1),unit)
    tail=c[max(0,at-12):at]
    near=l[at:]<=edge+unit/2
    over=c[at:]>edge+unit/2
    returned=np.flatnonzero(near & (np.cumsum(over)>0))
    end=c[-1]
    return [np.log1p(len(c)-1-at),(end-edge)/width,(max(h[at:])-end)/width,(end-min(l[at:]))/width,
            float(np.mean(over)),(len(c)-1-at-int(returned[-1]))/len(near) if len(returned) else 1.,
            np.ptp(tail)/width,(np.median(tail[-4:])-np.median(tail[:4]))/width,
            np.ptp(c[-6:])/width,(end-np.median(c[-12:]))/width,
            (np.quantile(l[at-30:at],.1)-np.quantile(l[at-90:at-30],.1))/width]


def views(bars):
    end=len(bars)-1
    up,down=(measurements(bars,end,side) for side in ('long','short'))
    # Direction-symmetric input: the closer contested edge is the first view.
    near,far=sorted((up,down),key=lambda x:abs(x[1]))
    last=near+far
    prior=select_event(bars);recent=locate(bars)
    at,side=prior[:2]
    if side=='auto':side='long' if abs(up[1])<=abs(down[1]) else 'short'
    return dict(last=last,multi=last+measurements(bars,at,side)+measurements(bars,*recent[:2]),
                candidates=[[at,side],recent[:2]])


def run(study,source,directory):
    market=read(source/'读图行情.json');manifest=read(study/'manifest.json')
    old={r['n']:r for r in read(directory/'末端组合验核.json')['cases']}
    rows=[]
    for r in manifest:
        n=r['n'];ds=market[str(n)];assert fingerprint(ds)==r['sha']
        record=read(directory/f'修正后配对/predictions/{n:03}.json');at,side=old[n]['auto_entry']
        g=record['scores'][f'{at}_{side}']['control']['grades']
        allowed=g['dl']=='S' and g['pt'] in ('A','B','S') and g['lk'] in ('A','B','S') and g['sf'] in ('1st','2nd')
        rows.append(dict(**r,**views(ds['bars']),allowed=allowed,profile=old[n]['profile'],v3=old[n]['v3']))
    result=[]
    for profile in sorted({r['profile'] for r in rows}):
        train_groups=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
        train=[r for r in rows if r['split']=='development' and r['cluster'] in train_groups]
        for arm in ('last','multi'):
            model=make_pipeline(StandardScaler(),LogisticRegression(C=.10,max_iter=600))
            model.fit([r[arm] for r in train],[r['group'] for r in train])
            for r in rows:
                if r['profile']!=profile:continue
                assert r['cluster'] not in train_groups
                raw=str(model.predict([r[arm]])[0]);pred=raw if r['allowed'] else r['v3']
                result.append(dict(n=r['n'],sha=r['sha'],arm=arm,split=r['split'],profile=profile,actual=r['group'],
                                   raw=raw,approved=pred,candidates=r['candidates']))
    scores={}
    for r in result:
        for mode in ('raw','approved'):
            for group in ('all',r['split']):
                key=f"{r['arm']}_{mode}_{group}"
                scores.setdefault(key,Counter()).update(dict(total=1,hits=int(r[mode]==r['actual']),
                    false_watch=int(r[mode]!=NONE==r['actual']),missed_watch=int(r[mode]==NONE!=r['actual'])))
    save(directory/'自动多入口关注回放.json',dict(scores=scores,predictions=result))
    print(scores)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','directory'):p.add_argument(key,type=Path)
    a=p.parse_args();run(a.study,a.source,a.directory)
