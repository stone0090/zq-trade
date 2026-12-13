"""Treat the original band as lost after a confirmed close through both sides."""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from band_paths import features
from market_events_v8 import choose as choose_previous

DEPENDENCIES = (
    'band_paths_parameters.json','band_paths.py','boundary_ranges.py','level_bands_history.py',
    'boundary_visits_history.py','level_bands.py','boundary_visits.py',
    'market_events_v3.py','market_events_v4.py','market_events_v5.py','market_events_v7.py',
    'market_events_v8.py',
)


@lru_cache
def parameters():
    bank = json.loads(Path(__file__).with_name('band_paths_parameters.json').read_bytes())
    return tuple(np.array(bank[key]) for key in ('mean','scale','coef'))


def choose(bars, candidates, incumbent):
    prior,evidence=choose_previous(bars,candidates,incumbent)
    if prior != incumbent:
        return prior,evidence
    t,side=incumbent
    if t==len(bars)-1:
        return incumbent,{}
    other='short' if side=='long' else 'long'
    tracks,x=features(bars,t,side)
    if not tracks:
        return incumbent,{}
    mean,scale,coef=parameters()
    quality=((x[:,:10]-mean)/scale) @ coef
    track=tracks[int(np.argmax(quality))]
    back=track.reversed_at
    if back is None or (back,other) not in candidates:
        return incumbent,{}
    sign=track.orientation
    extreme=sign*bars[t]['Low' if sign==1 else 'High']
    closes=[sign*b['Close'] for b in bars[back:]]
    old_floor=min(sign*q for q in track.interval)
    breach_at=min(old_floor,extreme)
    if closes[0]>=breach_at or max(closes)>=old_floor:
        return incumbent,{}
    first=bars[back]
    if len(closes)==1 and sign*first['Open']>=old_floor:
        return incumbent,{}
    return (back,other), {'old_band':track.interval,'tests':track.tests,
                          'original_extreme':extreme*sign,'last_close':bars[-1]['Close']}
