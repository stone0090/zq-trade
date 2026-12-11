"""Group-disjoint location of the historical observation on a frozen chart."""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier


def read(path):
    return json.loads(path.read_text())


def proposals(ds):
    bars=ds['bars']
    o,h,l,c=(np.array([r[k] for r in bars]) for k in ('Open','High','Low','Close'))
    last=len(bars)-1
    coords=[]
    features=[]
    for i in range(max(96,last-100),last+1):
        typical=max(float(np.median(h[i-40:i]-l[i-40:i])),1e-8)
        for sign in (1,-1):
            # Only market evidence visible by the final frozen cutoff is allowed in this retrieval task.
            edge=float(np.quantile(h[i-90:i],.9) if sign==1 else np.quantile(l[i-90:i],.1))
            width=max(float(np.quantile(h[i-90:i],.9)-np.quantile(l[i-90:i],.1)),typical)
            lead=sign*(c[i]-c[i-1])/typical
            if lead < .15 and i!=last:
                continue
            recent=c[i:min(last,i+3)+1]
            x=[last-i, i==last, sign*(c[i]-o[i])/typical, lead,
               sign*(o[i]-c[i-1])/typical, (h[i]-l[i])/typical,
               sign*(c[i]-edge)/width, sign*(c[i-1]-edge)/width,
               sign*(c[i-1]-c[i-4])/typical,sign*(c[i-1]-c[i-12])/typical,
               sign*(c[i]-c[i-3])/typical,
               sign*(c[last]-c[i])/width,
               max(sign*(recent-c[i]))/typical,min(sign*(recent-c[i]))/typical,
               max(h[i-4:i])-min(l[i-4:i]), width]
            # Price-scale invariance for the last range feature.
            x[-2]=(x[-2]/width)
            x[-1]=width/typical
            coords.append((i,'long' if sign==1 else 'short',edge,width))
            features.append(x)
    return coords,np.array(features)


def run(source,out):
    m=read(out/'manifest.json')
    datasets=read(source/'读图行情.json')
    refs={x['n']:x for x in (read(p) for p in (out/'entries').glob('*.json'))}
    by_case={r['n']:proposals(datasets[str(r['n'])]) for r in m}
    results={}
    for profile in sorted((out/'profiles').glob('*.json')):
        train=set(read(profile)['train_clusters'])
        test=[r for r in m if read(out/'event-watch'/f"{r['n']:03}.json")['profile']==profile.stem]
        x,y,weights=[],[],[]
        for n,ref in refs.items():
            if ref['cluster'] not in train:
                continue
            coords,features=by_case[n]
            correct=np.array([i==ref['endpoint'] and side==ref['side'] for i,side,*_ in coords])
            if not correct.any():
                continue
            x.extend(features)
            y.extend(correct)
            weights.extend(np.where(correct,1,1/max(1,sum(~correct))))
        model=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=7,min_samples_leaf=18,
                                             l2_regularization=1,random_state=711,early_stopping=False)
        model.fit(x,y,sample_weight=weights)
        for r in test:
            assert r['cluster'] not in train
            coords,features=by_case[r['n']]
            scores=model.predict_proba(features)[:,1]
            chosen=coords[int(np.argmax(scores))]
            ref=refs.get(r['n'])
            results[str(r['n'])]=dict(event=chosen,profile=profile.stem,input_sha=r['sha'],
                                      candidate_count=len(coords),score=float(max(scores)),
                                      reference_available=any(i==ref['endpoint'] and side==ref['side']
                                          for i,side,*_ in coords) if ref else None)
    (out/'learned-events.json').write_text(json.dumps(results,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    run(args.source,args.out)
