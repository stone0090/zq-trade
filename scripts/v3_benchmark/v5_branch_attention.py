"""Estimate mutually exclusive standard-path states before assigning an observation horizon."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from evaluate_v3_frozen import LABELS,read,save
from v5_joint_replay import case_features
from v5_observation_path import evidence
from v3_entry_events import DIMS,RATED
from core.teacher_v3 import fingerprint

NONE=LABELS['other']
HORIZONS=tuple(LABELS.values())


def branch(grades):
    if grades['dl']!='S':return 'dl_stop'
    if any(grades[d] not in ('S','A','B') for d in ('pt','lk')):return 'platform_stop'
    if grades['sf']=='3rd':return 'consumed'
    marginal='B' in (grades['pt'],grades['lk'])
    if grades['sf'] not in ('1st','2nd'):return 'marginal_stopped' if marginal else None
    return 'marginal_open' if marginal else 'established'


def run(study,source,trial):
    cases=read(study/'manifest.json');market=read(source/'读图行情.json')
    coord=defaultdict(dict)
    for c in read(study/'full-visits-cells.json'):coord[c['n']][c['dim']]=c
    feature_names=read(study/'profiles-visits/development.json')['features']
    rows=[]
    for r in cases:
        n=r['n'];doc=read(source/f'{n:03}_逐维精读.json');ds=market[str(n)]
        assert fingerprint(doc)==r['annotation_sha'] and fingerprint(ds)==r['sha']
        c=coord[n]['dl']
        anchor=(c['at'],c['side'])
        g={dim:doc[dim+'_grade'] for dim in DIMS}
        known=branch(g)
        if any(g[dim] in RATED and (dim not in coord[n] or (coord[n][dim]['at'],coord[n][dim]['side'])!=anchor)
               for dim in ('pt','lk','sf')):
            known=None
        joint=read(trial/f'组合版全库回放/predictions/{n:03}.json')
        def vector(at,side):
            feats=case_features(ds,at,side,feature_names)
            if (at,side)==anchor:assert feats['sha']==c['input_sha']
            return [*feats['vector'],*evidence(ds['bars'],at,side)[-17:]]
        teach=vector(*anchor) if known is not None else None
        auto=teach if (joint['at'],joint['side'])==anchor and teach is not None else vector(joint['at'],joint['side'])
        rows.append(dict(n=n,sha=r['sha'],group=r['group'],split=r['split'],cluster=r['cluster'],profile=joint['profile'],
                         ref=known,teach=teach,auto=auto,base=joint['conservative']))
    out=[];scores=defaultdict(Counter)
    for name in sorted({r['profile'] for r in rows}):
        groups=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        tr=[r for r in rows if r['cluster'] in groups and r['split']=='development' and r['ref'] is not None]
        forest=RandomForestClassifier(n_estimators=160,max_depth=4,min_samples_leaf=3,random_state=711,n_jobs=1)
        forest.fit([r['teach'] for r in tr],[r['ref'] for r in tr])
        mapping={}
        for state in forest.classes_:
            freq=Counter(r['group'] for r in tr if r['ref']==state)
            mapping[state]=np.array([freq[h]+.25 for h in HORIZONS])/(sum(freq.values())+len(HORIZONS)*.25)
        for r in rows:
            if r['profile']!=name:continue
            assert r['cluster'] not in groups
            prob=forest.predict_proba([r['auto']])[0]
            path=forest.classes_[np.argmax(prob)]
            def best(v):return HORIZONS[int(np.argmax(v))]
            mixed=sum(p*mapping[s] for p,s in zip(prob,forest.classes_))
            pred=dict(hard=best(mapping[path]),mixed=best(mixed))
            pred['two_only']=pred['hard'] if pred['hard']==LABELS['fortnight'] else r['base']
            rec=dict(n=r['n'],sha=r['sha'],profile=name,state=path,actual_state=r['ref'],outputs=pred,
                     posteriors=dict(zip(forest.classes_,prob)),reference=r['group'])
            if r['ref'] in mapping:rec['given_state_horizon']=best(mapping[r['ref']])
            out.append(rec)
            for arm,v in pred.items():
                for cohort in ('all',r['split']):
                    scores[arm+'_'+cohort].update(dict(total=1,hit=int(v==r['group']),false_watch=int(v!=NONE==r['group']),
                        missed_watch=int(v==NONE!=r['group']),two_hit=int(v==r['group']==LABELS['fortnight'])))
    save(trial/'前置路径关注回放.json',dict(scores=scores,rows=out))
    print(scores)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.study,a.source,a.trial)
