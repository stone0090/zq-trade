"""Can a recovered right-hand dip distinguish a strong shoulder from a one-bar bounce?"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save,LABELS


def measure(bars,span,side):
    if not span:return None
    start,end=span['start'],min(span['end'],len(bars)-2);rows=bars[start:end+1]
    if len(rows)<32:return None
    sign=1 if side=='long' else -1
    h,l,c=(sign*np.asarray([r[k] for r in rows]) for k in (('High','Low','Close') if sign==1 else ('Low','High','Close')))
    scale=max(float(np.median(h-l)),1e-8);floor,roof=np.quantile(c,[.1,.9]);width=max(roof-floor,scale)
    indexes=np.arange(len(c)//2,len(c)-2)
    left=np.array([np.median(c[i-8:i]) for i in indexes])
    index=int(np.argmax((left-l[indexes])/scale));pivot=int(indexes[index]);anchor=left[index]
    found=np.flatnonzero(c[pivot:]>=anchor)
    first=pivot+int(found[0]) if len(found) else len(c)
    tail=c[first:];post=l[first:]
    used=first<len(c)-1 and anchor-l[pivot]>=scale
    lastcount=min(8,len(c))
    vals=[(anchor-l[pivot])/scale,(c[pivot]-l[pivot])/scale,
          (first-pivot)/max(len(c)-pivot,1),len(tail)/len(c),
          float(np.mean(tail>=anchor)) if len(tail) else 0.,
          float(np.min(post)-l[pivot])/width if len(post) else -1.,
          (np.median(c[-lastcount:])-floor)/width,np.ptp(c[-lastcount:])/width,
          (roof-np.median(c[-lastcount:]))/scale,np.mean(c[-lastcount:]>=anchor),
          (np.quantile(l[-lastcount:],.25)-np.quantile(l[:len(c)//2],.25))/width]
    return dict(facts=list(map(float,vals)),observed=bool(used),dip=start+pivot,reclaim=start+first if len(found) else None)


def run(study,source,d):
    m=read(study/'manifest.json');cs=read(study/'full-visits-cells.json');market=read(source/'读图行情.json')
    lk={c['n']:c for c in cs if c['dim']=='lk'};joints={};measures={}
    for r in m:
        n=r['n'];j=read(d/f'前置修正组合回放/predictions/{n:03}.json');joints[n]=j
        base=read(d/f'修正后配对/predictions/{n:03}.json')
        points=set(j['given'])|{f"{j['at']}_{j['side']}"}
        for k in points:
            at,side=k.split('_')
            measures[n,k]=measure(market[str(n)]['bars'][:int(at)+1],base['scores'][k]['control']['window'],side)
    records=[];stats=defaultdict(Counter)
    for profile in sorted({j['profile'] for j in joints.values()}):
        groups=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters']);tr=[]
        for r in m:
            n=r['n']
            if r['cluster'] not in groups or r['split']!='development' or n not in lk:continue
            c=lk[n];x=measures[n,f"{c['at']}_{c['side']}"]
            if x:tr.append((x['facts'],c['reference'] in ('A','S')))
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.10,max_iter=500))
        model.fit(*zip(*tr))
        for r in m:
            n=r['n'];j=joints[n]
            if j['profile']!=profile:continue
            assert r['cluster'] not in groups
            key=f"{j['at']}_{j['side']}";prior={**j['given'],key:j['grades']};final={};windows={}
            for k,old in prior.items():
                x=measures[n,k];g=dict(old)
                if x is not None:
                    prob=float(model.predict_proba([x['facts']])[0][list(model.classes_).index(True)])
                    windows[k]=dict(dip=x['dip'],reclaim=x['reclaim'],probability=prob)
                    if g['lk']=='B' and x['observed'] and prob>=.75:g['lk']='A'
                final[k]=g
            g=final[key]
            bounded=LABELS['fortnight'] if j['hypothesis']==LABELS['week'] and 'B' in (g['lk'],g['pt']) else j['hypothesis']
            horizon=bounded if j['gate'] and j['confidence']>=j['threshold'] else j['v3']
            if j['gate'] and j['confidence']>=j['threshold'] and horizon==LABELS['week']:
                assert all(g[dim] in ('A','S') for dim in ('lk','pt'))
            records.append(dict(n=n,profile=profile,measurements=windows,grades=final,horizon=horizon))
            for cohort in ('all',r['split']):
                stats[cohort]['exact']+=horizon==r['group']
            for c in [v for v in cs if v['n']==n]:
                k=f"{c['at']}_{c['side']}";dim=c['dim']
                hit=final[k][dim]==c['reference'];prev=prior[k][dim]==c['reference']
                for cohort in ('all',dim,r['split'],'exposed3' if n in (112,122,161) else 'other179'):
                    stats[cohort].update(dict(total=1,hit=int(hit),strict=int(hit and k==key),gains=int(hit and not prev),loss=int(prev and not hit)))
    save(d/'右肩收复回放.json',dict(scores=stats,rows=records))
    print(dict(stats['all']),dict(stats['lk']),dict(stats['other179']))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','d'):p.add_argument(key,type=Path)
    a=p.parse_args();run(a.study,a.source,a.d)
