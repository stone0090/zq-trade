"""Source-disjoint contour measurements for LK, with the entry close excluded."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v3_entry_events import DIMS, ORDER, STAGES, measure_entry
from v5_joint_replay import case_features


def contours(bars, side):
    first = len(bars) - int(measure_entry(bars,side)['proposal_bars'])
    before = bars[:first]
    high,low,close = (np.array([b[k] for b in before]) for k in ('High','Low','Close'))
    typical = (high+low+close)/3
    if side=='short':
        typical=-typical
    spread=high-low
    result=[]
    kernels=np.full((10,5),-2.)
    for i,pair in enumerate(combinations(range(5),2)):
        kernels[i,list(pair)]=3.
    for n in (96,32):
        unit=max(np.median(spread[-n:]),1e-8)
        for series in (typical,spread):
            z=(series[-n:]-np.median(series[-n:]))/unit
            for spacing in (1,2,4):
                windows=np.lib.stride_tricks.sliding_window_view(z,4*spacing+1)[:,::spacing]
                response=windows @ kernels.T / np.sqrt(30.)
                result.extend((response>0).mean(axis=0))
                result.extend((response>.75).mean(axis=0))
    return result


def run(study,source,trial):
    dest=trial/'右肩多尺度波形'
    data=read(source/'读图行情.json')
    meta={r['n']:r for r in read(study/'manifest.json')}
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    prior={r['n']:r for r in read(trial/'整理中断与承接/全库级联回放.json')['rows'] if r['arm']=='control'}
    cells=read(study/'full-visits-cells.json')
    refs={(c['n'],f"{c['at']}_{c['side']}"):c for c in cells if c['dim']=='lk'}
    material={}
    for n,r in meta.items():
        market=data[str(n)]
        assert fingerprint(market)==r['sha']
        base=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        cached=read(study/f'V5/features/{n:03}.json')['entries']
        for key,g in prior[n]['grades'].items():
            at,side=key.split('_')
            bars=market['bars'][:int(at)+1]
            label=refs.get((n,key))
            if label:
                assert fingerprint({**market,'bars':bars,'cutoff':bars[-1]['time']})==label['input_sha']
            material[n,key]=dict(n=n,key=key,lk=g['lk'],profile=base['profile'],cluster=r['cluster'],
                                split=r['split'],ref=label['reference'] if label else None,
                                identity=(r['symbol'],bars[-1]['time'],side),contour=contours(bars,side),
                                cached=cached.get(key))
    scores=defaultdict(Counter)
    output=[]
    for path in (trial/'前置修正组合回放').glob('*.joblib'):
        profile=path.stem
        bundle=joblib.load(path)
        tr=set(bundle['train_clusters'])
        test=[x for x in material.values() if x['profile']==profile]
        identities={x['identity'] for x in test}
        train=[x for x in material.values() if x['cluster'] in tr and x['split']=='development'
               and x['ref'] in ('A','B') and x['identity'] not in identities]
        unique={x['identity']:x for x in train}
        head=make_pipeline(StandardScaler(),LogisticRegression(C=.03,max_iter=500))
        head.fit([x['contour'] for x in unique.values()],[x['ref'] for x in unique.values()])
        joblib.dump(head,dest/f'{profile}.joblib')
        for x in test:
            n=x['n']
            assert x['cluster'] not in tr
            votes={'previous':x['lk'],'contour':x['lk'],'combined':x['lk']}
            probabilities=None
            if x['lk'] in ('A','B'):
                at,side=x['key'].split('_')
                if x['cached']:
                    cached=x['cached']['x']
                    vector=[cached['shape_'+name] for name in bundle['features']]+[
                        (STAGES if d=='sf' else ORDER).get(cached['v3_'+d+'_grade'],-1) for d in DIMS]
                else:
                    vector=case_features(data[str(n)],int(at),side,bundle['features'])['vector']
                old=bundle['grades']['lk']
                values={k:float(v) for k,v in zip(old.classes_,old.predict_proba([vector])[0])}
                assert max(values,key=values.get)==x['lk']
                old_a=values['A']/(values['A']+values['B'])
                new_a=float(head.predict_proba([x['contour']])[0][list(head.classes_).index('A')])
                votes['contour']='A' if new_a>=.5 else 'B'
                votes['combined']='A' if (old_a+new_a)/2>=.5 else 'B'
                probabilities=[old_a,new_a]
            output.append(dict(n=n,key=x['key'],profile=profile,ref=x['ref'],votes=votes,prob=probabilities))
            if x['ref']:
                for arm,answer in votes.items():
                    for cohort in ['all',x['split'],x['ref']]+(['hard'] if n in hard else []):
                        scores[arm+'/'+cohort].update(n=1,correct=int(answer==x['ref']),
                            fixed=int(answer==x['ref']!=x['lk']),lost=int(x['lk']==x['ref']!=answer))
    assert len(refs)==128 and scores['previous/all']['correct']==74 and scores['previous/all']['n']==128
    save(dest/'逐窗对照.json',dict(stats=scores,rows=output))
    print({k:dict(v) for k,v in scores.items() if k.endswith(('/all','/validation','/hard'))})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):
        p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
