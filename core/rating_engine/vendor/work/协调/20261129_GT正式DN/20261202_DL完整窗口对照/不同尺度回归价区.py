"""Isolate multi-scale mean reversion as a potential DL input family."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from 窗口对照输入 import HERE, read
from 早期DL入力取证 import inputs
from 形态输入单因素 import CAPTURE
from 推进与真实归还 import samples
from v3_entry_events import measure_entry


def dynamics(bars, side):
    """Use the closed pre-launch series. The two prices are paired per bar."""
    stop = len(bars) - int(measure_entry(bars, side)['proposal_bars'])
    sign = 1 if side == 'long' else -1
    prefix = np.asarray([[r[k] for k in ('Open', 'High', 'Low', 'Close')]
                         for r in bars[max(0, stop - 90):stop]], dtype=float)
    if len(prefix) < 8:
        raise ValueError('Insufficient closed history')
    unit = max(float(np.median(prefix[:, 1] - prefix[:, 2])), 1e-8)
    traded, close = sign * (prefix[:, 0] + prefix[:, 3]) / (2 * unit), sign * prefix[:, 3] / unit
    mid = float(np.median(traded))
    traded, close = traded - mid, close - mid
    lower, upper = np.quantile(traded, (.25, .75))
    fields = []
    for stream in (traded, close):
        one = max(float(np.mean(np.diff(stream) ** 2)), 1e-10)
        for lag in (4, 8, 16, 32):
            if len(stream) <= lag:
                fields.extend((0., 0.))
                continue
            first, second = stream[:-lag], stream[lag:]
            change = second - first
            outside = (first < lower) | (first > upper)
            next_inside = (second >= lower) & (second <= upper)
            fields.extend((float(np.log1p(np.mean(change ** 2) / (lag * one))),
                           float((outside & next_inside).sum() / max(outside.sum(), 1))))
        for block in np.array_split(stream, 3):
            extreme = np.quantile(block, (.10, .50, .90))
            fields.extend((float(np.mean(block < lower)), float(np.mean(block > upper)),
                           *(float(x) for x in extreme)))
    return np.asarray(fields)


def pairs(rows):
    universe = {r['id']: r for r in inputs()}
    for source in rows:
        row = universe[source['id']]
        at, side, _ = row['point']
        assert list(row['point']) == source['point']
        raw = np.asarray(source['feature_values'], dtype=np.float32)
        more = dynamics(row['chart']['bars'][:at + 1], side)
        yield {k: row[k] for k in ('id', 'role', 'symbol', 'market', 'truth', 'prior')} | {
            'legacy': raw,
            'extended': np.r_[raw, more],
        }


def train(x, y):
    forest = RandomForestClassifier(n_estimators=120, max_depth=3, min_samples_leaf=5,
                                     random_state=711, n_jobs=1,
                                     class_weight='balanced_subsample').fit(x, y)
    linear = make_pipeline(StandardScaler(), LogisticRegression(
        C=.2, max_iter=650, class_weight='balanced')).fit(x, y)
    return forest, linear


def classify(a, b, retained):
    if min(a, b) >= .90:
        return 'S'
    if max(a, b) <= .10:
        return 'C'
    return retained


def main():
    universe = list(pairs(read(CAPTURE)['rows']))
    counts = defaultdict(Counter)
    observations = []
    for split, fit, evaluate in samples(universe):
        truth = [r['truth'] == 'S' for r in fit]
        for arm in ('legacy', 'extended'):
            models = train(np.stack([row[arm] for row in fit]), truth)
            x = np.stack([row[arm] for row in evaluate])
            scores = [model.predict_proba(x)[:, 1] for model in models]
            stat = counts[split + '/' + arm]
            for row, a, b in zip(evaluate, *scores, strict=True):
                target = row['truth']
                old = row['prior']
                raw = 'S' if a + b > 1 else 'C'
                guarded = classify(a, b, old)
                stat['n'] += 1
                stat['head_hit'] += raw == target
                stat['baseline_hit'] += old == target
                stat['guarded_hit'] += guarded == target
                stat['gains'] += guarded == target != old
                stat['losses'] += old == target != guarded
                observations.append({k: row[k] for k in ('id', 'role', 'truth', 'symbol', 'market')}
                                    | dict(split=split, arm=arm, raw=raw, guarded=guarded,
                                           before=old, scores=[float(a), float(b)]))
    dependencies = (CAPTURE, Path(__file__))
    with (HERE / '不同尺度回归价区留出.json').open('x') as f:
        json.dump(dict(counts=counts, rows=observations,
                       hashes={str(p): sha256(p.read_bytes()).hexdigest() for p in dependencies}),
                  f, ensure_ascii=False, allow_nan=False, indent=2)
    for label, stat in counts.items():
        print(label, dict(stat), flush=True)


if __name__ == '__main__':
    main()
