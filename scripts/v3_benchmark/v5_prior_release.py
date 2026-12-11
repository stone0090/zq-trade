"""Locate a previous directional release before a separate adjustment on a frozen chart."""
import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v3_entry_events import measure_entry


def prior_runs(bars, side):
    sign = 1 if side == 'long' else -1
    launch = len(bars) - int(measure_entry(bars, side)['proposal_bars'])
    left = max(0, launch - 200)
    past = bars[left:launch]
    if len(past) < 5:
        return launch, []
    op, close = (sign * np.array([b[k] for b in past]) for k in ('Open', 'Close'))
    high_key, low_key = ('High', 'Low') if sign == 1 else ('Low', 'High')
    hi, lo = (sign * np.array([b[k] for b in past]) for k in (high_key, low_key))
    unit = max(float(np.median(hi - lo)), 1e-7)
    width = np.maximum(hi - lo, unit * .02)
    bodies = close - op
    pushes = set(np.flatnonzero((bodies >= unit) & (bodies >= .5 * width)))
    starts = sorted(set(find_peaks(-lo, prominence=.45 * unit, distance=2)[0]) | pushes)
    ends = sorted(set(find_peaks(hi, prominence=.45 * unit, distance=2)[0]) | pushes)
    travel = np.r_[0., np.cumsum(abs(np.diff(close)))]
    runs = []
    for end in ends:
        if end >= len(past) - 2:
            continue
        eligible = [s for s in starts if 0 <= end - s < 96]
        # Include short impulses and progressively deeper structural lows.
        shortlist = set(eligible[-3:])
        trough = np.inf
        for start in reversed(eligible):
            if lo[start] < trough - .15 * unit:
                shortlist.add(start)
                trough = lo[start]
        for start in sorted(shortlist):
            advance = (hi[end] - lo[start]) / unit
            net = (close[end] - op[start]) / unit
            if advance < 1 or net <= 0 or (start == end and end not in pushes):
                continue
            if hi[start:end+1].max() > hi[end] + unit or lo[start:end+1].min() < lo[start] - unit:
                continue
            path = (travel[end] - travel[start] + abs(close[start]-op[start])) / unit
            after = lo[end+1:]
            draw = (hi[end]-after.min()) / unit
            pre = hi[max(0,start-32):start]
            level = np.max(pre) if len(pre) else hi[start]
            features = [np.log1p(end-start), np.log1p(len(past)-end-1), np.log1p(advance),
                        net/advance, net/max(path,.01), draw/advance,
                        (hi[end]-level)/unit, (close[end]-level)/unit,
                        np.mean(close[end+1:] < hi[end]-.5*unit),
                        np.max(bodies[start:end+1])/unit, (close[-1]-hi[end])/unit,
                        (after.argmin()+1)/(len(after)+1)]
            runs.append((left+int(start), left+int(end), features))
    return launch, runs


def fit(charts):
    xs, ys, weights = [], [], []
    for chart in charts:
        if not chart['runs']:
            continue
        truth = np.asarray(chart['correct'])
        if chart['target'] and not truth.any():
            continue  # A missed reference cannot label every unrelated span positive.
        features = [r[2] for r in chart['runs']]
        for tag in (False, True):
            ix = np.flatnonzero(truth == tag)
            if len(ix):
                xs.extend(features[i] for i in ix)
                ys.extend([tag] * len(ix))
                weights.extend([.5/len(ix)] * len(ix))
    clf = make_pipeline(StandardScaler(), LogisticRegression(C=.3, max_iter=400))
    return clf.fit(xs, ys, logisticregression__sample_weight=weights)


def run(study, source, trial):
    meta = {r['n']:r for r in read(study/'manifest.json')}
    market = read(source/'读图行情.json')
    ledger = {n:(a,b) for n,a,b in [map(int,line.split()) for line in
              (trial/'SF先行段坐标监督.tsv').read_text().splitlines()]}
    charts = []
    for cell in read(study/'full-visits-cells.json'):
        n = cell['n']
        if cell['dim'] != 'sf' or meta[n]['split'] != 'development':
            continue
        if n not in ledger and cell['reference'] != '1st':
            continue
        target = ledger.get(n)
        note = read(source/f'{n:03}_逐维精读.json')['sf_note']
        if target:
            assert cell['reference'] == '2nd' and target[1] < cell['at']
            assert all(re.search(r'(?<!\d)' + str(pos) + r'(?!\d)', note) for pos in target)
        data = market[str(n)]
        bars = data['bars'][:cell['at']+1]
        assert fingerprint(data) == meta[n]['sha']
        assert fingerprint({**data,'bars':bars,'cutoff':bars[-1]['time']}) == cell['input_sha']
        launch, runs = prior_runs(bars, cell['side'])
        correct = [bool(target and abs(a-target[0])<=3 and abs(b-target[1])<=3) for a,b,_ in runs]
        profile = read(trial/f'前置修正组合回放/predictions/{n:03}.json')['profile']
        charts.append(dict(n=n, profile=profile, cluster=meta[n]['cluster'], side=cell['side'],
                           at=cell['at'], launch=launch, runs=runs, correct=correct,
                           target=target, note=note, sha=cell['input_sha']))
    assert len(ledger) == sum(bool(r['target']) for r in charts)
    out = []
    counts = Counter()
    for profile in sorted({r['profile'] for r in charts}):
        allowed = set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
        train = [r for r in charts if r['cluster'] in allowed]
        head = fit(train)
        for r in charts:
            if r['profile'] != profile:
                continue
            assert r['cluster'] not in allowed
            runs = r['runs']
            row = {k:v for k,v in r.items() if k not in ('runs','correct')}
            row.update(candidates=len(runs), available=any(r['correct']))
            if runs:
                scores = head.predict_proba([v[2] for v in runs])[:,1]
                order = np.argsort(-scores,kind='stable')
                strongest = max(range(len(runs)),key=lambda i:runs[i][2][2])
                row.update(pick=runs[order[0]][:2], strength_pick=runs[strongest][:2],
                           score=float(scores[order[0]]), exact=r['correct'][order[0]],
                           strength_exact=r['correct'][strongest],
                           top3=any(r['correct'][i] for i in order[:3]))
            if r['target']:
                counts.update(cases=1, available=int(row['available']), learned=int(row.get('exact',False)),
                              strongest=int(row.get('strength_exact',False)),top3=int(row.get('top3',False)))
            else:
                counts.update(first=1)
            out.append(row)
    save(trial/'SF先行段定位回放.json',dict(counts=counts,rows=sorted(out,key=lambda r:r['n'])))
    print(dict(counts))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for key in ('study','source','trial'):
        parser.add_argument(key,type=Path)
    run(**vars(parser.parse_args()))
