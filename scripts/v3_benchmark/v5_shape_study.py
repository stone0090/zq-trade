"""Compare multiscale candle shape and hierarchical opportunity prediction out of group."""
import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import RidgeClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction import DictVectorizer
from sklearn.model_selection import GroupKFold

from evaluate_v3_frozen import read,save,fingerprint
from v3_entry_events import DIMS,gated

NO='近两周没机会'
KERNELS=[]
for positives in combinations(range(7),2):
    ker=np.full(7,-2/7)
    ker[list(positives)]+=1
    KERNELS.append(ker)
KERNELS=np.array(KERNELS).T


def shape(bars,side):
    """Price displacement, range change and convolution responses at several scales."""
    close=np.array([b['Close'] for b in bars]); high=np.array([b['High'] for b in bars])
    low=np.array([b['Low'] for b in bars])
    x={}
    for length in (20,60,120,240):
        c=close[-length:];h=high[-length:];l=low[-length:]
        scale=max(np.quantile(h,.9)-np.quantile(l,.1),np.median(h-l),1e-9)
        sign=-1 if side=='short' else 1
        path=sign*(c-c[-1])/scale
        window=np.interp(np.linspace(0,len(path)-1,48),np.arange(len(path)),path)
        spread=(h-l)/scale
        for k in range(6):
            x[f'path{length}_{k}']=float(np.median(window[8*k:8*k+8]))
        for k in (1,3,6):
            spans=np.lib.stride_tricks.sliding_window_view(window,6*k+1)[:,::k]
            resp=spans@KERNELS
            for j in range(resp.shape[1]):
                x[f'curve{length}_{k}_{j}']=float(np.mean(resp[:,j]>.12))
        x[f'range{length}']=float(np.median(spread[-5:])/max(np.median(spread),1e-8))
    return x


def structural(x):
    return {k:v for k,v in x.items() if k.startswith(('V1','V2','v3')) or any(sub in k for sub in
        ('count','visits','tail_','contact','age','pullback','position','giveback','advance','gap','rejection','since_peak','proposal','peak_count'))}


def fit_heads(x,y,z,method):
    if len(set(y))==1:return np.repeat(y[0],len(z))
    if method=='linear':
        model=make_pipeline(DictVectorizer(sparse=False),StandardScaler(),RidgeClassifier(alpha=250))
    else:
        model=make_pipeline(DictVectorizer(sparse=False),RandomForestClassifier(
            n_estimators=128,max_features=.6,max_depth=5,min_samples_leaf=3,random_state=777,n_jobs=1))
    return model.fit(x,y).predict(z)


def horizon_model(x,y,z):
    """Learn eligibility and then maturity, with class prior applied once."""
    gate=make_pipeline(DictVectorizer(sparse=False),ExtraTreesClassifier(
        n_estimators=180,min_samples_leaf=2,max_features=.6,class_weight='balanced',random_state=711))
    gate.fit(x,[v!=NO for v in y])
    positive=gate.predict_proba(z)[:,list(gate.classes_).index(True)]
    xp=[a for a,b in zip(x,y) if b!=NO]
    yp=[v for v in y if v!=NO]
    grade=fit_heads(xp,yp,z,'forest')
    return [v if chance>=.5 else NO for chance,v in zip(positive,grade)]


def run(source,study):
    dest=study/'V5';manifest=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    datasets=read(source/'读图行情.json');refs={}
    for c in cells: refs.setdefault((c['n'],f"{c['at']}_{c['side']}"),{})[c['dim']]=c['reference']
    rows=[];tasks=[];auto={}
    for m in manifest:
        n=m['n'];item=read(dest/'features'/f'{n:03}.json');ds=datasets[str(n)]
        assert fingerprint(ds)==item['input_sha']==m['sha']
        for key,entry in item['entries'].items():
            end,side=key.split('_');bars=ds['bars'][:int(end)+1]
            side=entry['x']['v3_direction'] if side=='auto' else side
            raw=structural(entry['x'])
            measure=shape(bars,side)
            row=dict(n=n,key=key,raw=raw,shape=measure,y=refs.get((n,key),{}))
            if row['y']:tasks.append(row)
            if key==item['located']:auto[n]=row
            if key==item['last']:last=row
        start=auto[n]
        horizon={**item['auto'],**{'end'+k:v for k,v in last['raw'].items()},
                 **{'origin'+k:v for k,v in start['raw'].items()}}
        horizon.update({'end'+k:v for k,v in last['shape'].items() if not k.startswith('curve')})
        horizon.update({'origin'+k:v for k,v in start['shape'].items() if not k.startswith('curve')})
        rows.append(dict(n=n,x=horizon,y=m['group']))
    dev=[c for c in manifest if c['split']=='development']
    folds=[([dev[i] for i in a],[dev[i] for i in b]) for a,b in GroupKFold(4).split(dev,groups=[r['cluster'] for r in dev])]
    folds.append((dev,[c for c in manifest if c['split']=='validation']))
    by_case={}
    for train,test in folds:
        assert not {m['cluster'] for m in train}&{m['cluster'] for m in test}
        tr,te=({m['n'] for m in s} for s in (train,test))
        hr,ht=([r for r in rows if r['n'] in g] for g in (tr,te))
        yp=horizon_model([r['x'] for r in hr],[r['y'] for r in hr],[r['x'] for r in ht])
        for row,v in zip(ht,yp):by_case[row['n']]={'horizon':v,'given':{},'auto':{}}
        observed=[r for r in tasks if r['n'] in te]
        automatic=[auto[r['n']] for r in ht]
        for name in ('linear','forest'):
            predictions=[{} for _ in observed+automatic]
            for d in DIMS:
                fit=[r for r in tasks if r['n'] in tr and d in r['y']]
                def vector(r):
                    return {**r['raw'],**r['shape']}
                yp=fit_heads([vector(r) for r in fit],[r['y'][d] for r in fit],
                             [vector(r) for r in observed+automatic],name)
                for row,v in zip(predictions,yp):row[d]=str(v)
            for i,(r,v) in enumerate(zip(observed+automatic,predictions)):
                k='given' if i<len(observed) else 'auto'
                key=r['key']
                if key.endswith('_auto'):key=key.replace('_auto','_'+str(r['raw']['v3_direction']))
                by_case[r['n']][k].setdefault(key,{})[name]=gated(v)
    report={}
    for split in ('all','development','validation'):
        selected={c['n']:c['group'] for c in manifest if split=='all' or c['split']==split}
        h=Counter(g for n,g in selected.items() if by_case[n]['horizon']==g)
        cset=[c for c in cells if c['n'] in selected]
        def score(c,k,model):
            return by_case[c['n']][k].get(f"{c['at']}_{c['side']}",{}).get(model,{}).get(c['dim'])==c['reference']
        report[split]=dict(total=len(selected),correct=sum(h.values()),group=dict(h),cells=len(cset))
        for k in ('given','auto'):
            for name in ('linear','forest'):
                report[split][k+'_'+name]={d:sum(score(c,k,name) for c in cset if c['dim']==d) for d in DIMS}
    save(dest/'shape-outputs.json',by_case);save(dest/'shape-scores.json',report);print(report['all'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('study',type=Path)
    args=parser.parse_args();run(args.source,args.study)
