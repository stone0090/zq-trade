"""Require independent evidence that the 90th candle is outside the active range."""
from functools import lru_cache
from pathlib import Path

import joblib

from counted_membership import at_position
from market_events_v11 import weights
from market_events_v15 import DEPENDENCIES as SHARED
from market_events_v15 import accept, choose, short_evidence as separate_layer
from price_layer import signature
from scripts.v3_benchmark.v3_entry_events import measure_entry

DEPENDENCIES=(*SHARED,'market_events_v15.py','counted_membership.py','counted_membership.joblib')


@lru_cache
def classifier():
    return joblib.load(Path(__file__).with_name('counted_membership.joblib'))['model']


def short_evidence(bars,at,side):
    old=separate_layer(bars,at,side)
    if old:
        return old
    prefix=bars[:at+1]
    if side=='short':
        m=max(b['High'] for b in prefix)+min(b['Low'] for b in prefix)
        prefix=[{**b,'Open':m-b['Open'],'Close':m-b['Close'],'High':m-b['Low'],'Low':m-b['High']}
                for b in prefix]
    end=at-int(measure_entry(prefix,'long')['proposal_bars'])
    prior=at_position(prefix,end,end-89,'long')
    if prior is None:
        return {}
    probability=float(classifier().predict_proba([prior])[0,0])
    if probability<.9:
        return {}
    value=signature(prefix,at,'long')
    if value is None:
        return {}
    layer={name:float(weights()[name].predict_proba([value])[0,1]) for name in ('linear','tree')}
    return {**layer,'90th':probability} if min(layer.values())>=.8 else {}
