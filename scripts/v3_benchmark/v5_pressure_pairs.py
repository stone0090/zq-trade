"""Cross-source pairwise ranking of causal, competing resistance levels."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v5_band_rank import candidates, model


def contains_price(center, interval, highs):
    low, high = interval
    if low <= center <= high:
        return True
    # Match only the exact market quote at a decimal reference endpoint.
    return any(center == float(np.float32(edge)) and center in highs for edge in interval)


def visit_features(bars, band):
    high, low, close = (np.asarray([r[k] for r in bars]) for k in ('High','Low','Close'))
    unit = max(float(np.median(high-low)), 1e-8)
    lower, upper = band
    middle = (lower+upper)/2
    touches = np.flatnonzero((high >= lower) & (low <= upper))
    visits = []
    for i in touches:
        if not visits or np.any(high[visits[-1][-1]+1:i] < lower-unit*.5):
            visits.append([])
        visits[-1].append(int(i))
    valid = []
    trace = []
    for idx, group in enumerate(visits):
        peak = max(group, key=lambda i:high[i])
        end = visits[idx+1][0] if idx+1<len(visits) else len(high)
        below = np.flatnonzero(high[group[-1]+1:end] < lower-unit*.5)
        if not len(below):
            continue
        away = group[-1]+1+int(below[0])
        dist = (high[peak]-middle)/unit
        depth = (middle-min(low[away:end]))/unit
        # Closing above the band and a wick approaching from below carry different evidence.
        approached = peak>0 and close[peak-1] <= upper
        retained = close[peak] <= upper
        trace.append((peak,away,round(float(dist),4),round(float(depth),4),bool(approached and retained)))
        if approached and retained:
            valid.append((peak,dist,depth))
    misses = [abs(v[1]) for v in valid]
    depths = [v[2] for v in valid]
    aligned = [v for v in valid if abs(v[1]) <= .5]
    features = [len(valid),len(aligned),len(trace)-len(valid),
                np.median(misses) if valid else 0, np.median(depths) if valid else 0,
                (aligned[-1][0]-aligned[0][0])/len(bars) if aligned else 0,
                len(valid)/max(1,len(visits)),
                np.mean(close>upper), np.mean(close[-8:]>upper)]
    return features, trace


def pair_model(training, field):
    xs, ys, weights = [], [], []
    for chart in training:
        labels = chart['truth']
        good, bad = np.flatnonzero(labels), np.flatnonzero(~labels)
        if not len(good) or not len(bad):
            continue
        x = chart[field]
        differences = (x[good,None,:]-x[bad][None,:,:]).reshape(-1,x.shape[1])
        for sign in (1,-1):
            xs.extend(sign*differences)
            ys.extend([int(sign==1)]*len(differences))
            weights.extend([.5/len(differences)]*len(differences))
    clf = make_pipeline(StandardScaler(with_mean=False),
                        LogisticRegression(C=.2, fit_intercept=False, random_state=711,max_iter=500))
    return clf.fit(xs,ys,logisticregression__sample_weight=weights)


def point_model(training):
    x,y,w=[],[],[]
    for row in training:
        t=row['truth']
        if t.all() or not t.any():
            continue
        x.extend(row['original']);y.extend(t);w.extend(np.where(t,.5/sum(t),.5/sum(~t)))
    return model(x,y,w)


def run(study, source, trial):
    meta = {r['n']:r for r in read(study/'manifest.json')}
    cells = {c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='pt'}
    prices = read(source/'读图行情.json')
    dataset=[]
    for r in read(trial/'价带错因诊断/output.json')['rows']:
        n=r['n'];c=cells[n];at=c['at'];key=f"{at}_{c['side']}"
        doc=read(trial/f'修正后配对/predictions/{n:03}.json')['scores'][key]
        assert doc['sha']==r['prefix_sha']==c['input_sha'] and c['side']=='long'
        ds=prices[str(n)]
        assert fingerprint(ds)==meta[n]['sha']
        win=doc['a']['window']
        rows=ds['bars'][win['start']:min(win['end']+1,at)]
        info=candidates(rows,ds['bars'][at]); pool=info['pool']
        highs={b['High'] for b in rows}
        truth=np.array([contains_price(np.mean(b),r['explicit_price'],highs) for b in pool])
        facts,trace=zip(*(visit_features(rows,b) for b in pool))
        history=read(trial/f'价带排序回放/predictions/{n:03}.json')
        old=history['rows'][key]['rank']['band']
        dataset.append(dict(n=n,profile=history['profile'],cluster=meta[n]['cluster'],truth=truth,
                            pool=pool,trace=trace,start=win['start'],old=pool.index(tuple(old)),
                            original=info['x'],enriched=np.column_stack((info['x'],facts)),
                            interval=r['explicit_price'],sha=c['input_sha']))
    scores=defaultdict(Counter);cases=[]
    for profile in sorted({r['profile'] for r in dataset}):
        clusters=set(read(study/f'profiles-visits/{profile}.json')['train_clusters'])
        tr=[r for r in dataset if r['cluster'] in clusters]
        base=point_model(tr)
        pair=pair_model(tr,'original')
        visits=pair_model(tr,'enriched')
        for r in dataset:
            if r['profile']!=profile:continue
            assert r['cluster'] not in clusters
            indices=dict(stored=r['old'],point=int(np.argmax(base.predict_proba(r['original'])[:,1])),
                paired=int(np.argmax(pair.decision_function(r['original']))),
                visits=int(np.argmax(visits.decision_function(r['enriched']))))
            record=dict(n=r['n'],cluster=r['cluster'],prefix=r['sha'],start=r['start'],covered=bool(r['truth'].any()),selected={})
            for arm,idx in indices.items():
                hit=bool(r['truth'][idx]);prev=bool(r['truth'][r['old']])
                record['selected'][arm]=dict(band=r['pool'][idx],hit=hit,visits=r['trace'][idx])
                for scope in ('all',r['cluster']):
                    scores[arm+'/'+scope].update(n=1,correct=int(hit),gain=int(hit and not prev),loss=int(prev and not hit))
            cases.append(record)
    assert len(cases)==65
    save(trial/'PT同图成对回放.json',dict(scores=scores,cases=cases))
    print({k:dict(v) for k,v in scores.items() if k.endswith('/all')},sum(r['covered'] for r in cases))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.study,a.source,a.trial)
