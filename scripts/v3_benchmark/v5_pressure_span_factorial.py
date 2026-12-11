"""Diagnose center and width errors at a fixed automatic PT window."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v5_band_close_transition import observed_layers
from v5_band_diagnostic import reaction_facts


def run(study, source, trial):
    dest = trial / '整理中断与承接'
    prior = read(dest / '收盘跨层与恢复回放.json')['rows']
    market = read(source / '读图行情.json')
    windows = {r['n']:r for r in read(trial / '开发父窗监督.json')}
    folds = {p.stem:set(read(p)['train_clusters']) for p in (study / 'profiles-visits').glob('*.json')}
    rows = []
    for r in prior:
        n = r['n']
        parent = windows[n]
        ds = market[str(n)]
        at = parent['at']
        assert fingerprint({**ds, 'bars':ds['bars'][:at+1], 'cutoff':ds['bars'][at]['time']}) == r['sha']
        w = read(trial / f'修正后配对/predictions/{n:03}.json')['scores'][f'{at}_long']['a']['window']
        bars = ds['bars'][w['start']:min(at, w['end']+1)]
        a = r['arms']['market']['trace']['band']
        b = r['arms']['known_price']['trace']['band']
        ac, bc = np.mean(a), np.mean(b)
        ah, bh = (a[1]-a[0])/2, (b[1]-b[0])/2
        bands = dict(market=a, given_center=[bc-ah,bc+ah], given_width=[ac-bh,ac+bh], given_both=b)
        record = dict(n=n, target=r['target'], profile=r['profile'], cluster=r['cluster'], arms={})
        for key, band in bands.items():
            quality, trace = observed_layers(bars, band)
            x = list(map(float,reaction_facts(bars,band))) + quality
            if key in ('market', 'given_both'):
                stored = r['arms']['market' if key=='market' else 'known_price']['enriched']
                np.testing.assert_array_equal(stored,x)
            record['arms'][key] = dict(band=band, x=x, recovered=len(trace['after_return']))
        rows.append(record)
    scores = defaultdict(Counter)
    for r in rows:
        allowed = folds[r['profile']]
        assert r['cluster'] not in allowed
        train = [v for v in rows if v['cluster'] in allowed and v['target'] in ('A','B')]
        r['answers'] = {}
        for key in r['arms']:
            for fit in {key,'given_both'}:
                head = make_pipeline(StandardScaler(), LogisticRegression(C=.25, class_weight='balanced',
                                                                          max_iter=500))
                head.fit([v['arms'][fit]['x'] for v in train], [v['target'] for v in train])
                pred = str(head.predict([r['arms'][key]['x']])[0])
                arm = f'{fit}/{key}'
                r['answers'][arm] = pred
                scores[arm].update(cases=1,hit=int(pred==r['target']))
                scores[arm][r['target']+'→'+pred] += 1
    assert scores['market/market']['hit']==33 and scores['given_both/given_both']['hit']==47
    save(dest / '主价带中心及宽度隔离回放.json',dict(scores=scores,rows=rows))
    for key, v in sorted(scores.items()):
        print(key, v['hit'], v['A→A'], v['B→B'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('study','source','trial'):
        parser.add_argument(name,type=Path)
    run(**vars(parser.parse_args()))
