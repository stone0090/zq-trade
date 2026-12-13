"""Train on proven cut ownership while leaving unclear parts of the start untouched."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import GroupKFold

from 多切点整理归属 import probes, datasets
from 旧突破候选回归验收 import read, write
from scripts.v3_benchmark.modular_v5.contracts import digest

HERE=Path(__file__).resolve().parent
OUT=HERE/'区间监督整理归属留出.json'
SOURCES=(HERE/'回原价独立抽样',HERE/'同段起点第三来源')


def new_charts():
    for folder in SOURCES:
        raw=folder/'行情输入.json'
        notes=folder/'裸图逐例判读.md'
        source=folder/'起点区间人工参考.json'
        if source.exists():
            r=read(source)
            assert r['input']==sha256(raw.read_bytes()).hexdigest()
            assert r['notes']==sha256(notes.read_bytes()).hexdigest()
        else:
            r=read(folder/'人工逐例参考.json')
            assert r['input_sha']==sha256(raw.read_bytes()).hexdigest()
            assert r['notes_sha']==sha256(notes.read_bytes()).hexdigest()
        labels={r['id']:r for r in r['rows']}
        for row in read(raw):
            chart=row['prefix']['dataset']
            k=row['prefix']['sha256']
            assert k==digest(chart)
            mark=labels[k]
            p=(row['at'],row['side'])
            assert p==tuple(mark['point'])
            d=probes(chart,p)
            if d is None:
                continue
            yield {k_:row[k_] for k_ in ('symbol','market')} | d | dict(id=k,point=p,grade=mark['grade'],
                      group=row['market']+'/'+row['symbol'],role=folder.name,
                      lower=mark.get('lower'),upper=mark.get('upper'))


def with_proof(r):
    lo=r.get('lower')
    hi=r.get('upper')
    if r['actual_start'] is not None:
        lo=hi=r['actual_start']
    elif lo is None:
        lo,hi=(0,r['q']) if r['grade']=='S' else (r['q']+1,np.inf)
    proven=[True if line>=hi else False if line<lo else None for line in r['cuts']]
    return r|dict(known=proven,start_bounds=(lo,hi))


def train(certain,extra,knowledge):
    if knowledge=='none':
        take=certain
    elif knowledge=='bounds':
        take=certain+[r for r in extra if r['actual_start'] is not None or r['lower'] is not None]
    else:
        take=certain+extra

    x=[]
    y=[]
    w=[]
    for r in take:
        observed=[(j,v) for j,v in enumerate(r['known']) if v is not None]
        if not observed:
            continue
        weight=1. if r['role']=='development' else .5
        for j,v in observed:
            x.append(r['matrix'][j])
            y.append(v)
            w.append(weight/len(observed))
    model=ExtraTreesClassifier(n_estimators=180,min_samples_leaf=5,max_features=.7,
                 class_weight='balanced',random_state=3001)
    return model.fit(x,y,w)


def split(train,external):
    labels=[r['group'] for r in train]
    for _,test in GroupKFold(5).split(train,groups=labels):
        selected=[train[i] for i in test]
        yield 'held_symbol',selected,{r['group'] for r in selected},set(),set()
    for market in sorted({r['market'] for r in train}):
        selected=[r for r in train if r['market']==market]
        yield 'held_market',selected,{r['group'] for r in selected},{market},set()
    for role in sorted({r['role'] for r in external}):
        selected=[r for r in external if r['role']==role]
        yield 'held_source/'+role,selected,{r['group'] for r in selected},set(),{role}


def evaluate():
    original,independent,paired=datasets()
    external=[r|dict(actual_start=None) for r in new_charts()]
    for r in original+independent:
        r['lower']=None
        r['upper']=None
    fitting=list(map(with_proof,original))
    sources=list(map(with_proof,independent+external))
    stats=defaultdict(Counter)
    forecasts=[]
    for code,test,blocked,markets,roles in split(fitting,sources):
        exact=[r for r in fitting if r['group'] not in blocked]
        extra=[r for r in sources if r['group'] not in blocked and
                      r['market'] not in markets and r['role'] not in roles]
        assert not {r['group'] for r in exact+extra}&blocked
        assert not {r['id'] for r in exact+extra}&{r['id'] for r in test}
        controls=[r for r in paired if r['group'] in blocked] if code.startswith('held_') and not roles else []
        for knowledge in ('none','bounds','all'):
            model=train(exact,extra,knowledge)
            summary=stats[code+'/'+knowledge]
            groups=defaultdict(dict)
            for r in test+controls:
                raw=model.predict_proba(r['matrix'])[:,1]
                monotone=IsotonicRegression(y_min=0,y_max=1).fit_transform(r['cuts'],raw)
                p=float(monotone[r['cuts'].index(r['q'])])
                if 'source' in r:
                    groups[r['source']][r['length']]=p
                    continue
                value='S' if p>=.5 else 'C'
                summary.update(n=1,graded=r['grade'] in ('C','S'),right=value==r['grade'])
                for z,label in zip(monotone,r['known'],strict=True):
                    if label is not None:
                        summary.update(known_cuts=1,correct_cuts=bool((z>=.5)==label))
                forecasts.append({k:r[k] for k in ('id','group','symbol','market','grade','role','point')} |
                             dict(experiment=code,arm=knowledge,p=p))
            for v in groups.values():
                summary.update(paired=1,both=v[78]<.5<=v[102],ordered=v[78]<v[102])
    write(OUT,dict(stats=stats,forecasts=forecasts,
                   inputs={str(p):sha256(p.read_bytes()).hexdigest()
                           for p in (Path(__file__),*(folder/'行情输入.json' for folder in SOURCES))}))
    print({k:dict(v) for k,v in stats.items()},flush=True)


if __name__=='__main__':
    evaluate()
