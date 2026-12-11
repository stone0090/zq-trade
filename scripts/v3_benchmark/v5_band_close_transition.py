"""Trace confirmed close-side changes separately from full-body crossings."""
import argparse
from pathlib import Path

import numpy as np
from v5_band_recovery_quality import layer_quality, run


def price_equals(quote, edge):
    return quote == edge or quote == float(np.float32(edge))


def side(price, band):
    lo, hi = band
    if price < lo and not price_equals(price, lo):
        return -1
    if price > hi and not price_equals(price, hi):
        return 1
    return 0


def close_transitions(rows, band):
    previous_side = 0
    ups, downs = [], []
    for i, bar in enumerate(rows):
        direction = side(bar['Close'], band)
        if direction:
            if previous_side == -direction:
                (ups if direction == 1 else downs).append(i)
            previous_side = direction
    return ups, downs


def post_recovery_returns(rows, band, start):
    seen_lower = start >= 0
    entered = None
    groups = []
    breaks = []
    for i in range(start + 1, len(rows)):
        b = rows[i]
        if side(b['Close'], band) == 1:
            if entered is not None:
                breaks.append([entered, i])
            seen_lower = False
            entered = None
        elif side(b['High'], band) == -1:
            if entered is not None:
                peak = max(range(entered, i), key=lambda idx: rows[idx]['High'])
                groups.append([entered, peak, i])
            seen_lower = True
            entered = None
        elif seen_lower and entered is None and side(b['Low'], band) != 1:
            entered = i
    return groups, breaks, entered


def observed_layers(rows, band):
    original, tr = layer_quality(rows, band)
    ups, downs = close_transitions(rows, band)
    last_up = ups[-1] if ups else -1
    back = next((i for i in downs if i > last_up), None) if ups else -1
    groups, breaks, pending = post_recovery_returns(rows, band, back if back is not None else len(rows))
    unit = max(float(np.median([r['High']-r['Low'] for r in rows])), 1e-8)
    spans = [g[2] - g[0] for g in groups]
    phases = [(rows[g[1]]['High'] - band[0]) / unit for g in groups]
    extra = [len(ups), len(downs), len(ups) - len(set(ups) & set(tr['crosses'])),
             int(bool(ups) and back is None), len(groups), len(breaks), pending is not None,
             min(spans) if groups else 0, np.ptp(phases) if groups else 0]
    tr.update(close_up=ups, close_down=downs, last_back=back, after_return=groups,
              interrupted=breaks, pending=pending)
    return original + list(map(float, extra)), tr


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('study','source','trial'):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()), indicator=observed_layers, output='收盘跨层与恢复回放.json')
