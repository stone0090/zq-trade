"""Can same-direction legacy windows rescue the parent's location, without copying grades?"""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save
from v5_onset_rank import arrays,descriptors


def hit(span,ref):
    l,h=span
    return abs(l-ref['start'])<=3 and abs(h-ref['end'])<=3 and (h-l+1>=90)==(ref['end']-ref['start']+1>=90)


def pick(pool,model):
    if len(pool)==1:return 0,1.
    strength=[]
    for i,(_,f) in enumerate(pool):
        rivals=[f-g for j,(_,g) in enumerate(pool) if i!=j]
        scores=model.predict_proba(rivals)[:,list(model.classes_).index(1)]
        strength.append((float(min(scores)),float(np.mean(scores))))
    winner=max(range(len(pool)),key=lambda i:strength[i])
    return winner,strength[winner][0]


def run(study,source,directory):
    refs={r['n']:r for r in read(directory/'开发父窗监督.json')}
    snapshots=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');market={};pairs=[]
    cases=[r for r in read(directory/'旧版同结构验核.json')['cells'] if r['dim']=='dl']
    for r in cases:
        n=r['n'];at,side=r['entry'].split('_');at=int(at)
        data=arrays(snapshots[str(n)]['bars'][:at+1],side)
        spans=[r['chosen']]+[v['span'] for v in r['legacy'].values() if v['direction']==side]
        pool=[];seen=set()
        for span in spans:
            if not span or not all(isinstance(v,int) for v in span) or tuple(span) in seen:continue
            l,h=span
            if not 0<=l<h<=at:continue
            f=descriptors(data,l,h)
            if f is None:continue
            seen.add(tuple(span));pool.append((span,f))
        market[n]=(r,pool)
        if n not in refs:continue
        ref=refs[n];assert ref['sha']==r['sha']
        for a,x in pool:
            if not hit(a,ref):continue
            for b,y in pool:
                if hit(b,ref) or abs(a[0]-b[0])<12:continue
                pairs.append((ref['cluster'],n,x-y))
    reports=[];stats=Counter()
    for path in sorted((study/'profiles-visits').glob('*.json')):
        groups=set(read(path)['train_clusters'])
        fit=[v for group,_,v in pairs if group in groups]
        clf=make_pipeline(StandardScaler(with_mean=False),LogisticRegression(C=.07,fit_intercept=False,max_iter=500))
        clf.fit([*fit,*[-v for v in fit]],[1]*len(fit)+[0]*len(fit))
        for n,(r,pool) in market.items():
            if profiles[str(n)]['profile']!=path.stem:continue
            preferred=None;prob=0.
            if pool and r['entry'].endswith('_long'):
                idx,prob=pick(pool,clf);preferred=pool[idx][0]
            guarded=preferred if preferred is not None and prob>=.8 else r['chosen']
            row=dict(n=n,entry=r['entry'],reference=r['reference'],source_sha=r['sha'],baseline=r['chosen'],
                     picked=preferred,guarded=guarded,confidence=prob,eligible=len(pool),profile=path.stem)
            reports.append(row)
            if n in refs:
                assert refs[n]['cluster'] not in groups
                stats['rated_coordinates']+=1
                stats['pool']+=any(hit(s,refs[n]) for s,v in pool)
                for arm in ('baseline','picked','guarded'):
                    s=row[arm];stats[arm+'_coord']+=bool(s and hit(s,refs[n]))
                    stats[arm+'_exact']+=bool(s and list(s)==[refs[n]['start'],refs[n]['end']])
            stats['total_dl']+=1
    assert len(reports)==182
    save(directory/'旧版本供窗排序.json',dict(stats=stats,training_preferences=len(pairs),rows=reports))
    print(len(pairs),stats)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','directory'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.study,a.source,a.directory)
