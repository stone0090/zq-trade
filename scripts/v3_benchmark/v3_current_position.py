"""Measure whether the earlier setup is still relevant at the chart's final cutoff."""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier

OTHER='近两周没机会'


def read(p):
    return json.loads(p.read_text())


def measure(bars, event):
    at=event['entry_end']
    sign=1 if event['side']=='long' else -1
    prior=bars[max(0,at-90):at]
    price=event.get('band_reference')
    if price is None:
        idx='High' if sign==1 else 'Low'
        price=float(np.quantile([r[idx] for r in prior],.9 if sign==1 else .1))
    scale=max(float(np.median([r['High']-r['Low'] for r in prior])),1e-8)
    rows=bars[at:]
    close=np.array([sign*(r['Close']-price)/scale for r in rows])
    near=[i for i,r in enumerate(rows) if r['Low']-.25*scale<=price<=r['High']+.25*scale]
    after=near[-1] if near else 0
    return [len(rows)-1, close[0],close[-1],float(max(close)),float(min(close)),close[-1]-max(close),
            sum(close<0)/len(close),len(near),len(rows)-1-after,close[-1]-close[after],
            float(np.ptp(close[-4:])),float(np.mean(close[-4:])),float(np.std(close[-12:])),
            (max(r['High'] for r in prior)-min(r['Low'] for r in prior))/scale]


def run(source,out):
    rows=read(out/'manifest.json')
    ds=read(source/'读图行情.json')
    results={r['n']:read(out/'event-watch'/f"{r['n']:03}.json") for r in rows}
    x={r['n']:measure(ds[str(r['n'])]['bars'],results[r['n']]) for r in rows}
    dest=out/'position-watch'
    dest.mkdir(exist_ok=True)
    for f in (out/'profiles').glob('*.json'):
        clusters=set(read(f)['train_clusters'])
        # The entry proposal is the unsupervised OHLC-only locator. Grade model outputs
        # do not enter the cutoff classifier's features, including during fitting.
        train=[r for r in rows if r['cluster'] in clusters and r['split']=='development']
        model=RandomForestClassifier(n_estimators=100,min_samples_leaf=6,max_depth=3,random_state=711,n_jobs=1)
        model.fit([x[r['n']] for r in train],[r['group']==OTHER for r in train])
        for r in rows:
            n=r['n']
            if results[n]['profile']!=f.stem:
                continue
            assert r['cluster'] not in clusters
            prob=float(model.predict_proba([x[n]])[0,list(model.classes_).index(True)])
            old=results[n]['horizon']
            pred=OTHER if prob>.5 else old
            (dest/f'{n:03}.json').write_text(json.dumps(dict(input_sha=r['sha'],profile=f.stem,
                position_measurements=x[n],rejection_probability=prob,before=old,horizon=pred),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    run(args.source,args.out)
