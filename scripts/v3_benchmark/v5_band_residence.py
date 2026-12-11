"""Evaluate whether time spent at a previously tested layer predicts continued attention."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np
from scipy.signal import find_peaks

from evaluate_v3_frozen import LABELS, fingerprint, read, save
from v5_observation_path import evidence, scorer


def price_layer(bars, at, side):
    start = max(0, at - 100)
    prior = bars[start:at]
    sign = 1 if side == 'long' else -1
    upper_key = 'High' if side == 'long' else 'Low'
    highs = np.array([sign * row[upper_key] for row in prior])
    scale = max(float(np.median([r['High'] - r['Low'] for r in prior])), 1e-8)
    peaks, props = find_peaks(highs, distance=3, prominence=scale)
    pools = []
    for peak in peaks:
        neighbors = abs(highs[peaks] - highs[peak]) <= .5 * scale
        members = peaks[neighbors]
        if len(members) >= 2:
            pools.append((len(members), np.mean(props['prominences'][neighbors]), int(members[-1]),
                          float(np.median(highs[members])), members))
    if not pools:
        return [0.] * 11, None
    count, _, _, center, members = max(pools, key=lambda v: v[:3])
    post = np.array([(sign * r['Close'] - center) / scale for r in bars[at:]])
    zone = np.where(post > .5, 1, np.where(post < -.5, -1, 0))
    above = np.flatnonzero(zone == 1)
    retest = np.flatnonzero((np.arange(len(zone)) > above[0]) & (zone <= 0)) if above.size else []
    last = int(retest[-1]) if len(retest) else None
    values = [1, np.log1p(count), (members[-1] - members[0]) / len(prior), np.mean(zone == 1),
              np.mean(zone == 0), np.mean(zone == -1), np.mean(zone[-6:] == 0),
              np.mean(zone[1:] != zone[:-1]) if len(zone) > 1 else 0,
              int(last is not None), post[-1] - post[last] if last is not None else 0,
              post[-1]]
    return list(map(float, values)), dict(center=sign * center, unit=scale,
                                          prior_touches=(start + members).tolist(),
                                          last_return=None if last is None else at + last)


def bounded(g, proposed, confidence, rec):
    if not rec['gate'] or confidence < rec['threshold']:
        return rec['v3']
    if proposed == LABELS['week'] and 'B' in (g['pt'], g['lk']):
        return LABELS['fortnight']
    return proposed


def run(study, source, trial):
    clocks = {c['n']: c for c in read(study/'full-visits-cells.json') if c['dim'] == 'dl'}
    market = read(source/'读图行情.json')
    models = {p.stem: joblib.load(p) for p in (trial/'前置修正组合回放').glob('*.joblib')}
    rows = []
    for r in read(study/'manifest.json'):
        n = r['n']
        ds = market[str(n)]
        rec = read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        assert fingerprint(ds) == rec['source'] == r['sha']
        def view(at, side):
            original = evidence(ds['bars'], at, side)
            extra, trace = price_layer(ds['bars'], at, side)
            return original, original + extra, trace
        given = view(clocks[n]['at'], clocks[n]['side'])
        auto = view(rec['at'], rec['side'])
        rows.append((r, rec, given, auto))
    none, week, two = (LABELS[k] for k in ('other', 'week', 'fortnight'))
    stats = defaultdict(Counter)
    predictions = []
    for name, bundle in models.items():
        clusters = set(bundle['train_clusters'])
        training = [(g[1], r['group'] != none) for r, _, g, _ in rows
                    if r['split'] == 'development' and r['cluster'] in clusters]
        extended = scorer(training)
        for r, rec, _, (original, extra, trace) in rows:
            if rec['profile'] != name:
                continue
            assert r['cluster'] not in clusters
            pace = bundle['attention'][1].predict_proba([original])[0][list(bundle['attention'][1].classes_).index(True)]
            att = float(extended.predict_proba([extra])[0][list(extended.classes_).index(True)])
            def choose(p):
                proposal = none if p < .5 else (two if pace > .5 else week)
                confidence = 1-p if p < .5 else p * max(pace, 1-pace)
                return bounded(rec['grades'], proposal, confidence, rec)
            assert choose(rec['watch_probability']) == rec['capped']
            pred = choose(att)
            truth, old = r['group'], rec['capped']
            for k in ('all', r['split'], truth):
                stats[k].update(n=1, exact=int(pred == truth), fixed=int(pred == truth != old),
                                lost=int(old == truth != pred), missed=int(pred == none != truth),
                                false=int(truth == none != pred))
            predictions.append(dict(n=r['n'], sha=r['sha'], layer=trace, original=old,
                                    tested=pred, reference=truth, probability=att, profile=name))
    assert len(predictions) == 182
    save(trial/'关键价层停留回放.json', dict(stats=stats, rows=predictions))
    print(dict(stats), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('study', 'source', 'trial'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.study, args.source, args.trial)
