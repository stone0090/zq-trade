"""Learn whether each earlier block belongs to the same terminal base, then decode one contiguous span."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from evaluate_v3_frozen import read,save
from v5_joint_replay import case_features,score_entry
from v5_legacy_parent_choice import hit
from v5_onset_rank import arrays


def sequence(bars,side,end):
    _,h,l,c=arrays(bars[:end+1],side)
    unit=max(float(np.median((h-l)[-60:])),1e-8)
    floor,roof=np.quantile(c[-36:],[.1,.9])
    width=max(roof-floor,unit)
    touch=(h>=roof-unit*.45)&(l<=roof+unit*.45)
    close_inside=(c>=floor-.5*unit)&(c<=roof+.5*unit)
    coords=np.arange(max(12,end-320),end-2,4)
    rows=[]
    for i in coords:
        start=max(0,i-7);stop=min(i+8,end+1)
        local=c[start:stop];bridge=c[i:end+1]
        low,high=np.quantile(local,[.15,.85]);mn,mx=np.quantile(bridge,[.08,.92])
        tracks=close_inside[i:end+1]
        outside=np.flatnonzero(np.diff(np.r_[False,~tracks,False])).reshape(-1,2)
        longest=max((b-a for a,b in outside),default=0)
        rows.append([(np.median(local)-floor)/width,(high-roof)/width,(low-floor)/width,
                     (mx-roof)/width,(mn-floor)/width,np.mean(tracks),np.mean(touch[i:end+1]),
                     np.mean(close_inside[start:stop]),np.mean(touch[start:stop]),
                     (c[stop-1]-c[start])/width,np.mean(h[start:stop]-l[start:stop])/unit,
                     (max(local)-min(local))/width,(np.median(bridge)-np.median(local))/width,
                     longest/len(bridge),np.median(abs(np.diff(bridge)))/unit])
    return coords,np.asarray(rows)


def decode(model,coords,features,end):
    p=np.clip(model.predict_proba(features)[:,list(model.classes_).index(True)],.02,.98)
    outside=np.r_[0.,np.cumsum(np.log1p(-p))[:-1]]
    inside=np.cumsum(np.log(p)[::-1])[::-1]
    best=int(np.argmax(outside+inside))
    return [int(coords[best]),end]


def run(study,source,d):
    meta=read(study/'manifest.json');ds=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json')
    refs={r['n']:r for r in read(d/'开发父窗监督.json')};training={}
    for n,ref in refs.items():
        ix,x=sequence(ds[str(n)]['bars'][:ref['at']+1],ref['side'],ref['end'])
        target=ix>=ref['start']
        training[n]=ix,x,target
    main={r['n']:read(d/f'组合版全库回放/predictions/{r["n"]:03}.json') for r in meta}
    rows={};scopes=defaultdict(Counter);coords_report=Counter()
    for path in sorted((d/'组合版全库回放').glob('*.joblib')):
        bundle=joblib.load(path);groups=set(bundle['train_clusters']);examples=[];ys=[];w=[]
        for n,(_,x,truth) in training.items():
            if refs[n]['cluster'] not in groups:continue
            examples.extend(x);ys.extend(truth);w.extend([60/len(x)]*len(x))
        model=HistGradientBoostingClassifier(max_iter=70,max_leaf_nodes=7,min_samples_leaf=25,l2_regularization=2,
            early_stopping=False,random_state=711).fit(examples,ys,sample_weight=w)
        for r in meta:
            n=r['n'];j=main[n]
            if j['profile']!=path.stem:continue
            assert r['cluster'] not in groups
            eps={(v['at'],v['side']) for v in cells if v['n']==n}|{(j['at'],j['side'])}
            rec=read(d/f'修正后配对/predictions/{n:03}.json')
            for at,side in eps:
                k=f'{at}_{side}';w0=rec['scores'][k]['control']['window'];gr=j['given'].get(k,j['grades'])
                chosen=None;ref=refs.get(n)
                if w0 and side=='long':
                    end=min(w0['end'],at-1);bars=ds[str(n)]['bars'][:at+1]
                    ix,x=sequence(bars,side,end)
                    chosen=decode(model,ix,x,end)
                    if ref and ref['at']==at and ref['side']==side:
                        orig=[w0['start'],w0['end']]
                        ix0,x0,_=training[n];oracle=decode(model,ix0,x0,ref['end'])
                        for arm,s in (('control',orig),('auto',chosen),('given_end',oracle)):
                            coords_report[arm+'_coord']+=hit(s,ref)
                            coords_report[arm+'_grade']+=(s[1]-s[0]+1>=90)==(ref['end']-ref['start']+1>=90)
                        coords_report['n']+=1
                    dl='S' if end-chosen[0]+1>=90 else 'C'
                    if gr['dl']!=dl:
                        v=case_features(ds[str(n)],at,side,bundle['features']);assert score_entry(v,bundle)==gr
                        gr=score_entry(v,bundle,dl)
                rows[n,k]=dict(chosen=chosen,grades=gr)
            auto=rows[n,f"{j['at']}_{j['side']}"]['grades']
            allowed=auto['dl']=='S' and all(auto[dim] in ('S','A','B') for dim in ('pt','lk')) and auto['sf'] in ('1st','2nd')
            h=j['hypothesis'] if allowed and j['confidence']>=j['threshold'] else j['v3']
            for s in ('all',r['split']):
                scopes[s]['four']+=h==r['group']
            for c in [v for v in cells if v['n']==n]:
                k=f"{c['at']}_{c['side']}";dim=c['dim']
                good=rows[n,k]['grades'][dim]==c['reference'];old=j['given'][k][dim]==c['reference']
                for s in ('all',dim,r['split']):
                    scopes[s].update(dict(total=1,hit=int(good),gain=int(good and not old),lost=int(old and not good),
                        strict=int(good and [c['at'],c['side']]==[j['at'],j['side']])))
    save(d/'连续归属全库回放.json',dict(scores=scopes,coordinates=coords_report,entries=[dict(n=n,key=k,**v) for (n,k),v in rows.items()]))
    print(scopes['all'],coords_report,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','d'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.study,a.source,a.d)
