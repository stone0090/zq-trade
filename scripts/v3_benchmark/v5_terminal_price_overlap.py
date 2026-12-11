"""Does shared price occupancy across three successive blocks recover a watch?"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS, fingerprint, read, save


def describe(rows):
    low, high, close = np.array([[v[k] for v in rows] for k in ('Low', 'High', 'Close')])
    span = max(high.max() - low.min(), 1e-10)
    centers = low.min() + (np.arange(32) + 0.5) * span / 32
    covers = (centers >= low[:, None]) & (centers <= high[:, None])
    body = []
    occupancy = []
    for inds in np.array_split(np.arange(len(rows)), 3):
        block = covers[inds].sum(axis=0).astype(float)
        # A narrow bar can fall between bin centers. Its close contributes a visit.
        for i in inds[~covers[inds].any(axis=1)]:
            block[np.argmin(abs(centers - close[i]))] += 1
        occupancy.append(block / block.sum())
        c = close[inds]
        body.extend([abs(c[-1] - c[0]) / span, (high[inds].max() - low[inds].min()) / span])
    a, b, c = occupancy
    overlap = [np.minimum(x, y).sum() for x, y in ((a, b), (b, c), (a, c))]
    overlap.extend([np.min(occupancy, axis=0).sum(), c.max(),
                    abs((a - c) @ centers) / span])
    return body, overlap


def fit(x, y):
    return make_pipeline(StandardScaler(), LogisticRegression(C=.1, max_iter=600)).fit(x, y)


def run(study, source, trial):
    dest = trial / '末段价格重叠'
    market = read(source / '读图行情.json')
    manifest = read(study / 'manifest.json')
    previous = read(trial / '释放可评与止步/断层单路行情结果.json')
    assignments = read(study / 'learned-events.json')
    hard = {v['n'] for v in read(trial / '完整性与分层.json')['cases'] if v['hard']}
    features = {}
    none, week, two = [LABELS[k] for k in ('other', 'week', 'fortnight')]
    for row in manifest:
        n = str(row['n'])
        assert row['sha'] == previous[n]['source_sha'] == fingerprint(market[n])
        pairs = [describe(market[n]['bars'][-w:]) for w in (24, 48)]
        simple = pairs[0][0] + pairs[1][0]
        features[row['n']] = {'close': simple, 'occupancy': simple + pairs[0][1] + pairs[1][1]}
    scores, results = defaultdict(Counter), []
    for path in sorted((study / 'profiles-visits').glob('*.json')):
        train_groups = set(read(path)['train_clusters'])
        train = [r for r in manifest if r['cluster'] in train_groups and r['split'] == 'development']
        targets = [r for r in manifest if assignments[str(r['n'])]['profile'] == path.stem]
        for arm in ('close', 'occupancy'):
            def build(rows, positive):
                return fit([features[r['n']][arm] for r in rows], [positive(r['group']) for r in rows])
            watch = build(train, lambda label: label != none)
            pace = build([r for r in train if r['group'] in (week, two)], lambda label: label == two)
            for r in targets:
                assert r['cluster'] not in train_groups
                n = r['n']
                old = previous[str(n)]
                base = pred = old['research_horizon']
                truth = r['group']
                g = old['grades']
                allowed = g['dl'] == 'S' and all(g[k] in ('S','A','B') for k in ('pt','lk')) and g['sf'] in ('1st','2nd')
                x = [features[n][arm]]
                if base == none and allowed and watch.predict(x)[0]:
                    pred = two if 'B' in (g['pt'],g['lk']) or pace.predict(x)[0] else week
                results.append(dict(n=n, arm=arm, old=base, pred=pred, label=truth, permitted=allowed))
                for scope in ['all', r['split']] + (['hard'] if n in hard else []):
                    scores[arm+'/'+scope].update(n=1, hit=int(pred==truth), false=int(pred!=none==truth),
                        missed=int(truth!=none==pred), fixed=int(base!=truth==pred), lost=int(pred!=truth==base))
    assert len(results)==len(manifest)*2
    save(dest/'全库回放.json',dict(scores=scores,rows=results))
    print(dict(scores))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('study','source','trial'):
        parser.add_argument(key,type=Path)
    run(**vars(parser.parse_args()))
