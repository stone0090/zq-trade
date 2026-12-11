"""Discriminate the beginning, confirming close, and later continuation of one leg."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from evaluate_v3_frozen import read,save,fingerprint
from v3_event_locator import proposals
from v5_onset_rank import arrays


def event_views(ds):
    keys,old=proposals(ds)
    data={side:arrays(ds['bars'],side) for side in ('long','short')}
    pre=[];ret=[]
    for at,side,*_ in keys:
        o,h,l,c=data[side]
        start=at-3
        unit=max(float(np.median(h[start-40:start]-l[start-40:start])),1e-8)
        zone=float(np.quantile(h[start-60:start],.9))
        earlier=np.max(h[start-8:start])
        prev=c[at-3:at+1]
        body=(c[at-2:at+1]-o[at-2:at+1])/unit
        change=np.diff(prev)/unit
        closed=(prev-zone)/unit
        new_high=(c[at]-max(h[at-3:at]))/unit
        pre.append([*body,*change,*closed,new_high,(c[at]-earlier)/unit,
                    (c[at]-l[at])/max(h[at]-l[at],unit*.02),
                    (min(l[at-2:at+1])-min(l[start-8:start]))/unit])
        observed=c[at+1:min(at+4,len(c))]
        following=[len(observed)]
        for step in range(3):
            i=min(at+1+step,len(c)-1)
            following.extend([(c[i]-c[at])/unit,(l[i]-l[at])/unit,(c[i]-zone)/unit])
        ret.append(following)
    return keys,{'old':old,'entry':np.column_stack((old,pre)),'retrieval':np.column_stack((old,pre,ret))}


def run(study,source,trial):
    ds=read(source/'读图行情.json');cases=read(study/'manifest.json')
    old={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    cells=read(study/'full-visits-cells.json');full=defaultdict(Counter);dl={}
    for c in cells:
        k=(c['at'],c['side']);full[c['n']][k]+=1
        if c['dim']=='dl':dl[c['n']]=k
    prices={}
    for m in cases:
        n=m['n'];market=ds[str(n)];assert fingerprint(market)==m['sha'];prices[n]=event_views(market)
    base=read(trial/'DL九十根单路回放/predictions.json')
    folder=trial/'整理中断与承接/原始行情分档回放'
    stats=defaultdict(Counter);rows=[]
    for path in sorted((trial/'前置修正组合回放').glob('*.joblib')):
        profile=path.stem;bundle=joblib.load(path)
        train=set(bundle['train_clusters'])
        for mode in ('old','entry','retrieval'):
            rank=bundle['locator']
            if mode!='old':
                xx=[];yy=[];ww=[]
                for n,r in old.items():
                    if r['cluster'] not in train:continue
                    coords,v=prices[n]
                    y=np.array([(i,s)==(r['endpoint'],r['side']) for i,s,*_ in coords])
                    if not np.any(y):continue
                    xx.extend(v[mode]);yy.extend(y);ww.extend(np.where(y,1,1/max(1,sum(~y))))
                rank=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=7,min_samples_leaf=18,
                         l2_regularization=1,random_state=711,early_stopping=False).fit(xx,yy,sample_weight=ww)
                joblib.dump(rank,folder/f'{mode}_detail_{profile}.joblib')
            for m in cases:
                n=m['n'];a=base[str(n)]
                if a['profile']!=profile:continue
                assert m['cluster'] not in train
                coords,v=prices[n];i=int(rank.predict_proba(v[mode])[:,1].argmax());chosen=coords[i][:2]
                before=(a['bar'],a['direction'])
                if mode=='old':assert before==chosen
                rows.append(dict(n=n,arm=mode,profile=profile,selected=chosen,old=before,ref=dl[n],sha=m['sha']))
                for scope in ('all',m['split']):
                    stats[mode+'/'+scope].update(cases=1,dl=int(chosen==dl[n]),cells=full[n][chosen],
                        rescue=int(chosen==dl[n]!=before),lost=int(before==dl[n]!=chosen),
                        same_direction=int(chosen[1]==dl[n][1]))
    save(trial/'整理中断与承接/分步启动定位.json',dict(stats=stats,rows=rows))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
