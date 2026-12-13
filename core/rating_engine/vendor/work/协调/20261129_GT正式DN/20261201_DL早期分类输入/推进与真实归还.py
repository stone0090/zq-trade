"""Measure whether the original prior-push extrema still represent an unreturned price move."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from 早期DL入力取证 import HERE, inputs, read
from v3_entry_events import measure_entry

CAPTURE=HERE/'早期DL评分路径-all.json'


def restitution(bars, side):
    start=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    b=bars[:start]
    sign=1 if side=='long' else -1
    columns=('Open','High','Low','Close') if sign==1 else ('Open','Low','High','Close')
    o,h,l,c=(sign*np.asarray([[r[k] for k in columns] for r in b])).T
    paid=(o+c)/2
    unit=max(float(np.median((h-l)[-90:])),1e-8)
    threshold=start-90
    vals=[]
    for width in (32,64,96):
        offset=max(0,start-width)
        g=np.minimum.accumulate(l[offset:])
        moment=offset+int(np.argmax(h[offset:]-g))
        origin=offset+int(np.argmin(l[offset:moment+1]))
        top=h[moment]
        origin_body=paid[origin]
        old_window=paid[max(0,origin-2):min(len(paid),origin+3)]
        old_ledge=max(origin_body,float(np.median(old_window)))
        later=np.arange(moment+1,start)
        below=(paid[later]<=old_ledge+.5*unit)&(c[later]<=old_ledge+.5*unit)
        twice=below[:-1]&below[1:]
        hits=np.flatnonzero(twice)
        duration=int(hits[-1]-hits[0]+2) if len(hits) else 0
        tail=paid[max(moment+1,start-10):]
        tail_value=float(np.median(tail)) if len(tail) else float(paid[-1])
        delta=top-l[origin]
        if not len(later):
            depth=0.
        else:
            depth=float(np.max(np.maximum(top-paid[later],0)))/max(abs(delta),unit)
        vals.extend([float((origin-threshold)/96),float((moment-threshold)/96),
                     float((top-origin_body)/unit),float((tail_value-origin_body)/unit),
                     float(duration/width),float(depth),
                     float(below.mean()) if len(below) else 0.,float(bool(len(hits)))])
    return np.asarray(vals)


def source():
    chart={r['id']:r for r in inputs()}
    for r in read(CAPTURE)['rows']:
        ctx=chart[r['id']]
        assert tuple(r['point'])==tuple(ctx['point'])
        at,side,_=ctx['point']
        prior=np.asarray(r['feature_values'],dtype=np.float32)
        feature=restitution(ctx['chart']['bars'][:at+1],side)
        yield dict(role=r['role'],market=r['market'],symbol=r['symbol'],id=r['id'],
                   truth=r['truth'],prior=r['prior'],base=prior,extended=np.r_[prior,feature])


def samples(rows):
    dev=[r for r in rows if r['role']=='development']
    groups=[r['market']+'/'+r['symbol'] for r in dev]
    for fit,test in GroupKFold(5).split(dev,groups=groups):
        yield 'held-symbol',[dev[i] for i in fit],[dev[i] for i in test]
    for market in sorted({r['market'] for r in dev}):
        yield 'held-market',[r for r in dev if r['market']!=market],[r for r in dev if r['market']==market]
    for role in sorted({r['role'] for r in rows if r['role']!='development'}):
        test=[r for r in rows if r['role']==role]
        excluded={(r['market'],r['symbol']) for r in test}
        yield 'independent/'+role,[r for r in dev if (r['market'],r['symbol']) not in excluded],test


def main():
    universe=list(source())
    count=Counter()
    entries=[]
    for split, learn, test in samples(universe):
        y=[r['truth']=='S' for r in learn]
        for arm in ('base','extended'):
            x=np.stack([r[arm] for r in learn])
            z=np.stack([r[arm] for r in test])
            forest=RandomForestClassifier(n_estimators=120,max_depth=3,min_samples_leaf=5,random_state=711,
                                          n_jobs=1,class_weight='balanced_subsample').fit(x,y)
            linear=make_pipeline(StandardScaler(),LogisticRegression(C=.2,max_iter=650,
                                              class_weight='balanced')).fit(x,y)
            for row,a,b in zip(test,forest.predict_proba(z)[:,1],linear.predict_proba(z)[:,1],strict=True):
                label='S' if (a+b)*.5>.5 else 'C'
                scope=f'{split}/{arm}'
                count[scope+'/n']+=1
                count[scope+'/head_hit']+=label==row['truth']
                for cutoff in (.8,.9):
                    picked='S' if min(a,b)>=cutoff else 'C' if max(a,b)<=1-cutoff else row['prior']
                    if picked!=row['prior']:
                        result='gain' if picked==row['truth'] else 'loss'
                        count[f'{scope}/{cutoff}/{row["prior"]}→{picked}/{result}']+=1
                entries.append({k:row[k] for k in ('id','truth','prior','symbol','market','role')}|
                               dict(split=split,arm=arm,forest=float(a),linear=float(b)))
    path=HERE/'推进与真实归还留出.json'
    with path.open('x') as f:
        json.dump(dict(stats=dict(count),rows=entries,source_sha=sha256(CAPTURE.read_bytes()).hexdigest(),
                       code_sha=sha256(Path(__file__).read_bytes()).hexdigest()),f,indent=2,allow_nan=False)
    print(dict(count),flush=True)


if __name__=='__main__':
    main()
