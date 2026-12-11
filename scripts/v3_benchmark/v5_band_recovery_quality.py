"""Audit PT recovery after crossing a price band, keeping the outer layer separate."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v5_band_diagnostic import auto_band, reaction_facts


def independent_returns(rows, band, unit):
    lo, hi = band
    visits = []
    start = None
    below_seen = False
    for i, b in enumerate(rows):
        if b['High'] < lo - unit * .5:
            if start is not None:
                peak = max(range(start, i), key=lambda j: rows[j]['High'])
                visits.append((start, peak, i))
                start = None
            below_seen = True
        elif start is None and below_seen and b['High'] >= lo and b['Low'] <= hi:
            start = i
            below_seen = False
    return visits


def layer_quality(rows, band):
    o, h, l, c = (np.array([b[k] for b in rows]) for k in ('Open', 'High', 'Low', 'Close'))
    unit = max(float(np.median(h - l)), 1e-8)
    lo, hi = band
    visits = independent_returns(rows, band, unit)
    crossed_up = np.flatnonzero(((o < lo) & (c > hi)) |
                                np.r_[False, (c[:-1] < lo) & (o[1:] > hi)])
    recovery = -1
    if len(crossed_up):
        back = np.flatnonzero(c[crossed_up[-1] + 1:] < lo)
        recovery = int(crossed_up[-1] + 1 + back[0]) if len(back) else len(rows)
    restored = [p for p in visits if p[0] > recovery]
    peaks = find_peaks(h, prominence=unit, distance=3)[0]
    outside = h[peaks][h[peaks] > hi + unit * .5]
    outer = None
    outer_visits = []
    if len(outside):
        center = min(outside, key=lambda price: (-sum(abs(outside - price) <= unit * .35), price))
        outer = [float(center - unit * .25), float(center + unit * .25)]
        outer_visits = independent_returns(rows, outer, unit)
    outer_peaks = {p[1] for p in outer_visits}
    separate = [p for p in restored if p[1] not in outer_peaks and h[p[1]] <= hi + unit * .5]
    distances = [(h[i] - (hi + lo) / 2) / unit for _, i, _ in separate]
    left = [(lo - min(l[a[2]:b[0]])) / unit for a, b in zip(separate, separate[1:]) if a[2] < b[0]]
    x = [bool(len(crossed_up)), recovery == len(rows), len(visits), len(restored), len(separate),
         len(restored) - len(separate), len(outer_visits), len(outer_peaks & {p[1] for p in visits}),
         np.ptp(distances) if distances else 0, np.median(left) if left else 0,
         min(left) if left else 0, (separate[-1][1] - separate[0][1]) / len(rows) if separate else 0]
    tr = dict(band=list(band), crosses=crossed_up.tolist(), back=recovery, inner=visits,
              restored=restored, clean=separate, outer=outer, outer_visits=outer_visits)
    return list(map(float, x)), tr


def run(study, source, trial, indicator=layer_quality, output='价带恢复分层回放.json'):
    dest = trial / '整理中断与承接'
    prior = read(trial / '价带错因诊断/output.json')['rows']
    parents = {r['n']:r for r in read(trial / '开发父窗监督.json')}
    markets = read(source / '读图行情.json')
    manifest = {r['n']:r for r in read(study / 'manifest.json')}
    assignments = read(study / 'learned-events.json')
    profiles = {p.stem:set(read(p)['train_clusters']) for p in (study / 'profiles-visits').glob('*.json')}
    design = []
    for previous in prior:
        n = previous['n']
        p = parents[n]
        market = markets[str(n)]
        assert fingerprint(market) == manifest[n]['sha'] and p['sha'] == previous['prefix_sha']
        past = read(trial / f'修正后配对/predictions/{n:03}.json')
        event = past['scores'][f"{p['at']}_long"]
        assert event['sha'] == p['sha']
        w = event['a']['window']
        def before(start, end):
            return market['bars'][start:min(p['at'], end+1)]
        ref, auto = before(p['start'], p['end']), before(w['start'], w['end'])
        prices = previous['explicit_price']
        row = dict(n=n, profile=assignments[str(n)]['profile'], cluster=p['cluster'], target=previous['y'],
                   original=previous['prior'], sha=p['sha'], arms={})
        for name, bars, band, start in [('known', ref, prices, p['start']),
                                        ('known_price', auto, prices, w['start']),
                                        ('market', auto, auto_band(auto), w['start'])]:
            extra, trace = indicator(bars, band)
            base = list(map(float, reaction_facts(bars, band)))
            row['arms'][name] = dict(base=base, enriched=base+extra, trace=trace, offset=start)
        design.append(row)
    scores = defaultdict(Counter)
    for r in design:
        allowed = profiles[r['profile']]
        assert r['cluster'] not in allowed
        tr = [v for v in design if v['cluster'] in allowed and v['target'] in ('A','B')]
        results = {'original':r['original'], 'constant':'A'}
        for name in r['arms']:
            for features in ('base','enriched'):
                model = make_pipeline(StandardScaler(), LogisticRegression(C=.25, class_weight='balanced',
                                                                           max_iter=500))
                model.fit([v['arms'][name][features] for v in tr], [v['target'] for v in tr])
                results[name+'/'+features] = str(model.predict([r['arms'][name][features]])[0])
        r['predicted'] = results
        for arm, pred in results.items():
            scores[arm].update(n=1, correct=int(pred==r['target']))
            scores[arm][r['target'] + '→' + pred] += 1
    assert len(design) == 65 and scores['known/base']['correct'] == 45
    save(dest / output, dict(scores=scores, rows=design))
    for arm, metrics in scores.items():
        print(arm, metrics['correct'], metrics['A→A'], metrics['B→B'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('study', 'source', 'trial'):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
