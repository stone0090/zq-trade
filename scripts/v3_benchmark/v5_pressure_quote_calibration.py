"""Infer both endpoints of a PT price band using other sources only."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read, save
from v5_band_close_transition import observed_layers
from v5_band_diagnostic import auto_band, reaction_facts


def evidence(bars):
    a = auto_band(bars)
    center = float(np.mean(a))
    h,l,c = (np.array([b[k] for b in bars]) for k in ('High','Low','Close'))
    unit = max(float(np.median(h-l)),1e-8)
    _, tr = observed_layers(bars, a)
    highs = [h[peak] for _,peak,_ in tr['inner']]
    local = np.array(highs) if highs else np.array([center])
    x = [len(highs), (a[1]-a[0])/unit, *np.quantile((local-center)/unit,[.1,.5,.9]),
         *np.quantile((h-center)/unit,[.75,.9,.97]), *np.quantile((c-center)/unit,[.8,.95]),
         (c[-1]-center)/unit, len(tr['close_up']), len(tr['outer_visits'])]
    return a, center, unit, x


def run(study, source, trial):
    dest = trial/'整理中断与承接'
    details = read(dest/'主价带中心及宽度隔离回放.json')['rows']
    data = read(source/'读图行情.json')
    parents = {r['n']:r for r in read(trial/'开发父窗监督.json')}
    folds = {p.stem:set(read(p)['train_clusters']) for p in (study/'profiles-visits').glob('*.json')}
    material = []
    for row in details:
        n = row['n']
        at = parents[n]['at']
        window = read(trial/f'修正后配对/predictions/{n:03}.json')['scores'][f'{at}_long']['a']['window']
        bars = data[str(n)]['bars'][window['start']:min(at,window['end']+1)]
        a, center, unit, features = evidence(bars)
        np.testing.assert_array_equal(a,row['arms']['market']['band'])
        ref = row['arms']['given_both']['band']
        # Half-width is positive; use a log scale so inversion preserves endpoint order.
        target = [(np.mean(ref)-center)/unit, np.log(max((ref[1]-ref[0])/(2*unit),.005))]
        material.append(dict(row=row,bars=bars,center=center,unit=unit,x=features,y=target))
    scores = defaultdict(Counter)
    output = []
    for profile, allowed in folds.items():
        held = [r for r in material if r['row']['profile']==profile]
        if not held:
            continue
        tr = [r for r in material if r['row']['cluster'] in allowed]
        assert all(r['row']['cluster'] not in allowed for r in held)
        xy = make_pipeline(StandardScaler(),Ridge(alpha=20)).fit([r['x'] for r in tr],[r['y'] for r in tr])
        y = np.array([r['y'] for r in tr])
        tr_ab = [r['row'] for r in tr if r['row']['target'] in ('A','B')]
        head = make_pipeline(StandardScaler(),LogisticRegression(C=.25,class_weight='balanced',max_iter=500))
        head.fit([r['arms']['given_both']['x'] for r in tr_ab],[r['target'] for r in tr_ab])
        for r in held:
            row=r['row']
            a=row['arms']['market']['band']
            ref=row['arms']['given_both']['band']
            record=dict(n=row['n'],cluster=row['cluster'],profile=profile,target=row['target'],arms={})
            bands={'market':a}
            for name, predicted in [('median',np.median(y,axis=0)),('learned',xy.predict([r['x']])[0])]:
                offset,logwidth=np.clip(predicted,y.min(axis=0),y.max(axis=0))
                center=r['center']+offset*r['unit']
                half=np.exp(logwidth)*r['unit']
                bands[name]=[float(center-half),float(center+half)]
            for name,band in bands.items():
                extra,_=observed_layers(r['bars'],band)
                facts=[*reaction_facts(r['bars'],band),*extra]
                pred=str(head.predict([facts])[0])
                if name=='market':
                    assert pred==row['answers']['given_both/market']
                error=float(sum(abs(k-j) for k,j in zip(band,ref))/(2*r['unit']))
                record['arms'][name]=dict(band=band,pred=pred,error=error)
                scores[name].update(n=1,exact=int(pred==row['target']),endpoint_error=error)
                scores[name][row['target']+'→'+pred]+=1
            output.append(record)
    assert len(output)==65 and scores['market']['exact']==40
    save(dest/'行情估计价带双端回放.json', dict(scores=scores,rows=output))
    for k,s in scores.items():
        print(k,s['exact'],s['A→A'],s['B→B'],round(s['endpoint_error']/s['n'],3))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','trial'):
        p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
