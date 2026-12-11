"""Fit exactly the previous grade head on all source-eligible, endpoint-bound labels."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from evaluate_v3_frozen import read,save
from v3_entry_events import DIMS,ORDER,STAGES,RATED,gated


def run(study,folder):
    cells=read(study/'full-visits-cells.json')
    manifest=read(study/'manifest.json')
    old={int(p.stem):read(p) for p in (study/'entries').glob('*.json')}
    clusters={r['n']:r['cluster'] for r in manifest}
    profiles={p.stem:read(p) for p in (study/'profiles-visits').glob('*.json')}
    events=read(study/'learned-events.json')
    ty={(r['n'],r['entry']):r for r in read(folder/'统一段回放.json')['rows']}
    cases={r['n']:read(folder/f"修正后配对/predictions/{r['n']:03}.json") for r in manifest}
    base_features=next(iter(profiles.values()))['features']
    market={};labeled=defaultdict(dict)
    for r in manifest:
        n=r['n'];inputs=read(study/f'V5/features/{n:03}.json')
        assert inputs['input_sha']==r['sha']
        for key,entry in inputs['entries'].items():
            if key not in cases[n]['scores']:continue
            x=entry['x'];assert entry['sha']==cases[n]['scores'][key]['sha']
            values=[x['shape_'+f] for f in base_features]
            values.extend((STAGES if d=='sf' else ORDER).get(x['v3_'+d+'_grade'],-1) for d in DIMS)
            market[n,key]=np.asarray(values,dtype=np.float32)
    for c in cells:
        k=f"{c['at']}_{c['side']}"
        assert (c['n'],k) in market and c['input_sha']==cases[c['n']]['scores'][k]['sha']
        labeled[c['n'],k][c['dim']]=c['reference']
    results={};stats=defaultdict(Counter)
    for profile,p in profiles.items():
        tr=set(p['train_clusters'])
        test=sorted((n,k) for n,k in labeled if events[str(n)]['profile']==profile)
        for n,k in test:assert clusters[n] not in tr
        for scope in ('historical','expanded'):
            heads={}
            for d in DIMS:
                examples=[]
                if scope=='historical':
                    for n,r in sorted(old.items()):
                        if r['cluster'] in tr and r['split']=='development' and r['reference'][d] in RATED:
                            examples.append((market[n,f"{r['endpoint']}_{r['side']}"],r['reference'][d]))
                else:
                    for (n,k),grades in sorted(labeled.items()):
                        if clusters[n] in tr and d in grades:
                            examples.append((market[n,k],grades[d]))
                x,y=zip(*examples)
                model=RandomForestClassifier(n_estimators=120,max_depth=3,min_samples_leaf=5,
                    class_weight='balanced_subsample' if d=='dl' else None,random_state=711,n_jobs=1)
                heads[d]=model.fit(x,y).predict([market[n,k] for n,k in test])
            for i,(n,k) in enumerate(test):
                x=market[n,k];raw={d:str(heads[d][i]) for d in DIMS}
                if max(x[base_features.index(f)] for f in ('v3_count','w32_count','w64_count','w96_count'))<90:raw['dl']='C'
                if raw['dn'] in ('A','S') and x[base_features.index('body_advance')]<=0:raw['dn']='待定'
                if scope=='historical':
                    if raw!=cases[n]['scores'][k]['raw']:
                        raise AssertionError((n,k,raw,cases[n]['scores'][k]['raw']))
                record=results.setdefault((n,k),{})
                record[scope]=gated(raw)
                if scope=='expanded':
                    record['expanded_ty']=gated({**raw,'ty':ty[n,k]['raw_ty']})
    for c in cells:
        n=c['n'];d=c['dim'];k=f"{c['at']}_{c['side']}"
        for arm,pred in results[n,k].items():
            hit=pred[d]==c['reference'];oldhit=ty[n,k]['grades'][d]==c['reference']
            for group in ('all',d,next(r['split'] for r in manifest if r['n']==n)):
                stats[arm+'_'+group].update(dict(hit=int(hit),total=1,corrected=int(hit and not oldhit),regressed=int(oldhit and not hit),
                    strict=int(hit and events[str(n)]['event'][:2]==[c['at'],c['side']])))
    save(folder/'同窗监督回放.json',dict(scores=stats,rows=[dict(n=n,entry=k,**arms) for (n,k),arms in results.items()]))
    print({k:dict(v) for k,v in stats.items() if k.endswith(('_all','_validation'))})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('study',type=Path);p.add_argument('folder',type=Path)
    args=p.parse_args();run(args.study,args.folder)
