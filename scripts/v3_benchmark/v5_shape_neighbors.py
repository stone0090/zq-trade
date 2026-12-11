"""Controlled shape retrieval: one exemplar per training source, local time alignment."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial.distance import cdist

from evaluate_v3_frozen import read,save
from v3_entry_events import gated


def shape(rows,side):
    sign=1 if side=='long' else -1
    h,l,c=(np.asarray([sign*r[k] for r in rows]) for k in (('High','Low','Close') if sign==1 else ('Low','High','Close')))
    unit=max(float(np.median(h-l)),1e-8)
    floor=np.quantile(l,.1);width=max(np.quantile(h,.9)-floor,unit)
    paths=[]
    for start in (0,len(c)//2):
        data=[]
        for ids in np.array_split(np.arange(start,len(c)),12):
            data.append([(np.quantile(l[ids],.2)-floor)/width,(np.median(c[ids])-floor)/width,
                         (np.quantile(h[ids],.8)-floor)/width])
        paths.append(data)
    return np.asarray(paths)


def distances(q,train,warp):
    total=np.zeros(len(train))
    for k in (0,1):
        cost=np.mean(abs(q[k][None,:,None,:]-train[:,k,None,:,:]),axis=-1)
        if not warp:
            total+=np.diagonal(cost,axis1=1,axis2=2).mean(axis=1)
            continue
        n=cost.shape[1];dp=np.full((len(train),n+1,n+1),np.inf)
        dp[:,0,0]=0.
        for i in range(1,n+1):
            for j in range(max(1,i-2),min(n,i+2)+1):
                dp[:,i,j]=cost[:,i-1,j-1]+np.minimum(dp[:,i-1,j-1],
                    np.minimum(dp[:,i-1,j],dp[:,i,j-1])+.025)
        total+=dp[:,-1,-1]/n
    return total/2


def run(study,source,directory):
    manifest=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    market=read(source/'读图行情.json');m={r['n']:r for r in manifest}
    records=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];k=f"{c['at']}_{c['side']}"
        entry=read(directory/f'修正后配对/predictions/{n:03}.json')['scores'][k]
        assert entry['sha']==c['input_sha']
        win=entry['control']['window']
        rows=market[str(n)]['bars'][win['start']:min(win['end']+1,c['at'])] if win else []
        records.append(dict(n=n,key=k,side=c['side'],ref=c['reference'],curve=shape(rows,c['side']) if len(rows)>=24 else None,
                            split=m[n]['split'],cluster=m[n]['cluster']))
    automatic=read(directory/'同窗监督回放.json')['rows']
    ctrl={(r['n'],r['entry']):r['expanded_ty'] for r in automatic}
    # This diagnostic changes only LK where it is currently active. Closed downstream remains closed.
    # For promotion following a C, reconstruct the ungated suffix separately before claiming full scores.
    predictions=[];sums={}
    for r in records:
        n=r['n'];actual=ctrl[n,r['key']]['lk'];profile=read(directory/f'组合版全库回放/predictions/{n:03}.json')['profile']
        groups=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters']);assert r['cluster'] not in groups
        tr=[v for v in records if v['split']=='development' and v['cluster'] in groups and v['curve'] is not None]
        for mode in ('aligned','warped'):
            chosen=[];pred=actual;veto=False
            if r['curve'] is not None and len(tr)>=3:
                dist=distances(r['curve'],np.stack([v['curve'] for v in tr]),mode=='warped')
                groups_used=set()
                for idx in np.argsort(dist):
                    v=tr[idx]
                    if v['cluster'] in groups_used:continue
                    groups_used.add(v['cluster']);chosen.append(dict(n=v['n'],cluster=v['cluster'],grade=v['ref'],distance=float(dist[idx])))
                    if len(chosen)==3:break
                if actual!='不适用' and len(chosen)==3 and len({v['grade'] for v in chosen})==1:
                    pred=chosen[0]['grade'];veto=pred!=actual
            predictions.append(dict(n=n,mode=mode,actual=r['ref'],old=actual,pred=pred,changed=veto,neighbors=chosen))
            for s in ('all',r['split']):
                sums.setdefault(mode+'_'+s,Counter()).update(dict(n=1,correct=int(pred==r['ref']),changed=int(veto),
                    gained=int(pred==r['ref']!=actual),lost=int(actual==r['ref']!=pred)))
    save(directory/'右肩相似案例回放.json',dict(scores=sums,rows=predictions))
    print(sums)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','directory'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.study,a.source,a.directory)
