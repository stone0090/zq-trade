"""Audit and compare time/side supervision on the exact same frozen proposals."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from evaluate_v3_frozen import read,save,fingerprint
from v3_event_locator import proposals


def run(study,source,trial):
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    ds=read(source/'读图行情.json')
    old={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    auto=read(trial/'DL九十根单路回放/predictions.json')
    weights=defaultdict(Counter);dl={};coords={};report=[];stats=defaultdict(Counter)
    for c in cells:
        k=(c['at'],c['side']);weights[c['n']][k]+=1
        if c['dim']=='dl':dl[c['n']]=k
    for m in meta:
        n=m['n'];data=ds[str(n)];assert fingerprint(data)==m['sha']
        keys,X=proposals(data)
        coords[n]=([v[:2] for v in keys],X)
    folder=trial/'整理中断与承接/原始行情分档回放'
    for path in sorted((trial/'前置修正组合回放').glob('*.joblib')):
        profile=path.stem;base=joblib.load(path)
        train=[m for m in meta if m['cluster'] in base['train_clusters'] and m['split']=='development']
        for name in ('previous','all_dl','cells'):
            rank=base['locator']
            if name!='previous':
                xs=[];ys=[];ws=[]
                for m in train:
                    n=m['n'];keys,X=coords[n]
                    ref={dl[n]:1} if name=='all_dl' else weights[n]
                    counts=np.array([ref.get(k,0) for k in keys]);pos=counts>0
                    if not pos.any():continue
                    xs.extend(X);ys.extend(pos);ws.extend(np.where(pos,counts/counts.sum(),1/max(1,sum(~pos))))
                rank=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=7,min_samples_leaf=18,
                              l2_regularization=1,random_state=711,early_stopping=False).fit(xs,ys,sample_weight=ws)
                joblib.dump(rank,folder/f'locator_{name}_{profile}.joblib')
            for m in meta:
                n=m['n'];a=auto[str(n)]
                if a['profile']!=profile:continue
                assert m['cluster'] not in base['train_clusters']
                keys,X=coords[n];ix=int(np.argmax(rank.predict_proba(X)[:,1]));selected=keys[ix]
                if name=='previous':assert selected==(a['bar'],a['direction'])
                for scope in ('all',m['split']):
                    stats[name+'/'+scope].update(cases=1,dl_hit=int(selected==dl[n]),cells_hit=weights[n][selected],
                                                 proposal_dl=int(dl[n] in keys),cells_ceiling=max([weights[n][k] for k in keys]))
                report.append(dict(n=n,arm=name,profile=profile,chosen=selected,correct_cells=weights[n][selected],
                                   reference=[list(k)+[v] for k,v in weights[n].items()]))
    prior_aligned=sum((r['endpoint'],r['side'])==dl[n] for n,r in old.items())
    save(trial/'整理中断与承接/入口坐标回放.json',dict(stats=stats,old_count=len(old),old_aligned=prior_aligned,rows=report))
    print(len(old),prior_aligned,dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
