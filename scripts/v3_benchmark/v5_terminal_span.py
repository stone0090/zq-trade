"""Isolated TY experiment: locate an aligned cluster of bodies before the launch."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v3_entry_events import gated, measure_entry


def measure(bars, side):
    sign=1 if side=='long' else -1
    o,c=(sign*np.array([r[k] for r in bars]) for k in ('Open','Close'))
    h,l=(sign*np.array([r[k] for r in bars]) for k in (('High','Low') if sign==1 else ('Low','High')))
    event=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    candidates=[]
    for gap in (0,1):
        stop=event-gap
        for length in range(3,9):
            start=stop-length
            typical=max(float(np.median(h[start-32:start]-l[start-32:start])),1e-8)
            close=c[start:stop];op=o[start:stop];high=h[start:stop];low=l[start:stop]
            upper=np.maximum(op,close);lower=np.minimum(op,close)
            overlap=np.maximum(0,np.minimum(high[1:],high[:-1])-np.maximum(low[1:],low[:-1]))
            overlap=float(np.median(overlap/np.maximum(typical*.05,np.minimum((high-low)[1:],(high-low)[:-1]))))
            slope=abs(np.polyfit(np.arange(length),close,1)[0])*(length-1)/typical
            body_span=(max(upper)-min(lower))/typical
            body_max=max(upper-lower)/typical
            dispersion=np.ptp(close)/typical
            compact=1/(1+slope+body_span+dispersion)
            strength=compact*(.5+.5*overlap)*np.sqrt(length)/(1+gap/length)
            level=float(np.quantile(h[max(0,start-90):start],.90))
            metrics=[length,gap,slope,body_span,body_max,dispersion,overlap,
                     (max(high)-min(low))/typical,(level-close[-1])/typical,
                     (c[event]-o[event])/typical,(c[-1]-o[event])/typical,
                     np.median(upper-lower)/typical,(h[-1]-c[-1])/typical]
            candidates.append((strength,start,stop-1,metrics))
    best=max(candidates,key=lambda item:item[0])
    four=max((r for r in candidates if r[3][0]>=4),key=lambda item:item[0])
    return dict(span=list(best[1:3]),launch=event,facts=[*map(float,best[3]),float(four[0]/best[0])])


def run(study,source,trial):
    ds=read(source/'读图行情.json')
    manifest=read(study/'manifest.json')
    cells=read(study/'full-visits-cells.json')
    target={c['n']:c for c in cells if c['dim']=='ty'}
    by_case={r['n']:r for r in read(trial/'末端组合验核.json')['cases']}
    measures={}; originals={}
    for r in manifest:
        n=r['n'];case=read(trial/f'修正后配对/predictions/{n:03}.json')
        assert fingerprint(ds[str(n)])==case['input_sha']==r['sha']
        for k,entry in case['scores'].items():
            bars=ds[str(n)]['bars'][:entry['at']+1]
            measures[n,k]=measure(bars,entry['side'])
            originals[n,k]=entry
    scores={};new={}
    for profile in sorted({r['profile'] for r in by_case.values()}):
        train=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
        selected=[target[r['n']] for r in manifest if r['cluster'] in train and r['split']=='development' and r['n'] in target]
        def features(c):return measures[c['n'],f"{c['at']}_{c['side']}"]['facts']
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.08,max_iter=500))
        model.fit([features(c) for c in selected],[c['reference'] for c in selected])
        for r in manifest:
            n=r['n']
            if by_case[n]['profile']!=profile:continue
            assert r['cluster'] not in train
            for c in by_case[n]['cells']:
                k=f"{c['at']}_{c['side']}"
                if (n,k) in new:continue
                entry=originals[n,k];obs=measures[n,k]
                grade=str(model.predict([obs['facts']])[0]);g=gated({**entry['raw'],'ty':grade})
                new[n,k]=dict(span=obs['span'],launch=obs['launch'],raw_ty=grade,grades=g,sha=entry['sha'])
    for c in cells:
        n=c['n'];k=f"{c['at']}_{c['side']}";d=c['dim'];out=new[n,k];assert c['input_sha']==out['sha']
        hit=out['grades'][d]==c['reference'];prev=c['candidate']==c['reference']
        for group in ('all',d,next(r['split'] for r in manifest if r['n']==n)):
            counts=scores.setdefault(group,Counter())
            counts.update(dict(total=1,given=int(hit),strict=int(hit and by_case[n]['auto_entry']==[c['at'],c['side']]),
                               corrected=int(hit and not prev),regressed=int(prev and not hit)))
    save(trial/'统一段回放.json',dict(scores=scores,rows=[dict(n=n,entry=k,**v) for (n,k),v in new.items()]))
    print(scores)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    a=p.parse_args();run(a.study,a.source,a.trial)
