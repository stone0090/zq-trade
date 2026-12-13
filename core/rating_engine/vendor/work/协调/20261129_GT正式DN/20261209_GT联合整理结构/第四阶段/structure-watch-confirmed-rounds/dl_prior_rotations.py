"""Retain a long DL when the alleged new zone had already traded and returned."""
from pathlib import Path
import runpy


def previous_visits(bars, side, parent, proof):
    sign = 1 if side == 'long' else -1
    start = proof['start']
    confirm = proof['confirmation'] - 1
    closes = [round(sign * candle['Close'], 9) for candle in bars[:proof['end']+1]]
    common = min(max(closes[start:start+2]), max(closes[confirm:confirm+2]))
    center = round(sign * proof['old_center'], 9)
    if common <= center:
        return None
    visits = []
    touch = None
    for i in range(parent[0], start):
        if closes[i] >= common and touch is None:
            touch = i
        if touch is None or closes[i] > center:
            continue
        accepted = any(min(closes[k:k+2]) >= common for k in range(touch, i-1))
        visits.append({'start': touch, 'return': i, 'accepted': accepted})
        touch = None
    if len(visits) < 2 or not any(visit['accepted'] for visit in visits):
        return None
    return {'parent': list(parent), 'old_center': proof['old_center'], 'price': sign * common,
            'prior_visits': visits, 'original_shortcut': proof}


def bind(gate, runtime):
    """Apply only to the first short-window gate. Later DL vetoes still run."""
    root = Path(gate).parent
    original_run = runpy.run_path

    def read(path, *args, **kwargs):
        loaded = original_run(path, *args, **kwargs)
        if Path(path) != root/'试算.py':
            return loaded
        namespace = loaded['cold'].__globals__
        original_area = namespace['new_area']
        def area(bars, side, at, end, parent):
            proof = original_area(bars, side, at, end, parent)
            if proof is not None and previous_visits(bars, side, parent, proof):
                return None
            return proof

        namespace['new_area'] = area
        return loaded

    runpy.run_path = read
    try:
        original_run(gate)['install'](runtime)
    finally:
        runpy.run_path = original_run
