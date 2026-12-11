"""Measure the path of a right shoulder; compare auto and reference spans separately."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save,fingerprint
from v3_entry_events import gated


def contour(bars,start,end,side):
    if end-start<15:
        return None
    rows=bars[start:end+1];s=1 if side=='long' else -1
    h,l,c=(s*np.array([r[k] for r in rows]) for k in (('High','Low','Close') if s==1 else ('Low','High','Close')))
    unit=max(float(np.median(h-l)),1e-8)
    floor=np.quantile(l,.10); span=max(np.quantile(h,.90)-floor,unit)
    path=[]
    for part in np.array_split(np.arange(len(c)),8):
        path.extend([(np.quantile(l[part],.15)-floor)/span,(np.median(c[part])-floor)/span,
                     (np.quantile(h[part],.85)-floor)/span])
    half=len(c)//2
    swings=[]
    for line,sgn in ((h,1),(l,-1)):
        peaks=find_peaks(sgn*line[half:],prominence=unit,distance=2)[0]+half
        swings.extend([(line[peaks[-1]]-line[peaks[-2]])/span if len(peaks)>=2 else 0.,
                       (c[-1]-line[peaks[-1]])/span if len(peaks) else 0.])
    pressure=np.quantile(h,.90)
    posterior=np.array_split(np.arange(len(c)),4)[-1]
    swings.extend([np.mean(c[posterior]>=pressure-.20*span),np.ptp(c[posterior])/span,
                   (np.median(c[-4:])-floor)/span,np.max(abs(np.diff(c[posterior])))/span])
    return np.asarray(path+swings,float)


def model(train,xfield):
    examples=[r for r in train if r.get(xfield) is not None]
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.05,max_iter=600))
    return model.fit([r[xfield] for r in examples],[r['truth'] for r in examples])


def run(study,source,folder):
    manifest=read(study/'manifest.json');cs=read(study/'full-visits-cells.json')
    ds=read(source/'读图行情.json');byid={r['n']:r for r in manifest}
    ks={(c['n'],c['dim']):c for c in cs};notes={r['n']:r for r in read(folder/'开发父窗监督.json')}
    fixed=read(folder/'末端组合验核.json')['cases'];profiles={r['n']:r['profile'] for r in fixed}
    ty={(r['n'],r['entry']):r for r in read(folder/'统一段回放.json')['rows']}
    cache={}; examples=[]
    for r in manifest:
        n=r['n'];base=read(folder/f'修正后配对/predictions/{n:03}.json')
        assert base['input_sha']==fingerprint(ds[str(n)])==r['sha']
        for k,entry in base['scores'].items():
            bars=ds[str(n)]['bars'][:entry['at']+1];win=entry['control']['window']
            x=contour(bars,win['start'],min(win['end'],entry['at']-1),entry['side']) if win else None
            cache[n,k]=(x,entry)
            ref=ks.get((n,'lk'))
            if ref is None or ref['input_sha']!=entry['sha'] or ref['side']!=entry['side']:continue
            note=notes.get(n)
            example=dict(n=n,cluster=r['cluster'],split=r['split'],truth=ref['reference'],old=ref['candidate'],auto=x)
            if note and note['sha']==entry['sha'] and note['side']==entry['side'] and x is not None:
                assert note['annotation_sha']==r['annotation_sha'] and 0<=note['start']<=note['end']<=entry['at']
                example['manual']=contour(bars,note['start'],min(note['end'],entry['at']-1),entry['side'])
            examples.append(example)
    assert len(examples)==128
    preds={};diagnostics=[];stats={}
    for name in set(profiles.values()):
        groups=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        tr=[r for r in examples if r['cluster'] in groups and r['split']=='development']
        auto=model(tr,'auto')
        pair=[r for r in tr if r.get('manual') is not None]
        paired={key:model(pair,key) for key in ('auto','manual')}
        for r in examples:
            if profiles[r['n']]!=name or r.get('manual') is None:continue
            assert r['cluster'] not in groups
            diagnostics.append(dict(n=r['n'],truth=r['truth'],control=r['old'],
                                    **{key:str(m.predict([r[key]])[0]) for key,m in paired.items()}))
        for (n,k),(x,entry) in cache.items():
            if profiles[n]!=name:continue
            assert byid[n]['cluster'] not in groups
            raw=dict(entry['raw'])
            if x is not None:
                raw['lk']=str(auto.predict([x])[0])
            if (n,k) in ty:
                raw['ty']=ty[n,k]['raw_ty']
            preds[n,k]=dict(grades=gated(raw),lk=raw['lk'],sha=entry['sha'])
    for c in cs:
        n=c['n'];d=c['dim'];k=f"{c['at']}_{c['side']}"
        pred=preds[n,k];hit=pred['grades'][d]==c['reference'];assert pred['sha']==c['input_sha']
        prev=ty[n,k]['grades'][d]==c['reference']
        for group in ('all',d,byid[n]['split']):
            stats.setdefault(group,Counter()).update(dict(total=1,hit=int(hit),corrected=int(hit and not prev),regressed=int(prev and not hit)))
    diag={k:sum(r[k]==r['truth'] for r in diagnostics) for k in ('auto','manual','control')}
    save(folder/'右肩分段回放.json',dict(scores=stats,paired_n=len(diagnostics),paired_scores=diag,paired=diagnostics,
                                      rows=[dict(n=n,entry=k,**v) for (n,k),v in preds.items()]))
    print(stats, len(diagnostics),diag)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','folder'):p.add_argument(k,type=Path)
    args=p.parse_args();run(args.study,args.source,args.folder)
