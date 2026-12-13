"""Require both price-layer estimates and reject an established long window."""
from functools import lru_cache
from pathlib import Path

import joblib

from price_layer import signature
from market_events_v10 import DEPENDENCIES as SHARED
from market_events_v10 import accept, choose

DEPENDENCIES=(*SHARED,'market_events_v10.py','price_layer.py','price_layer_parameters.joblib')


@lru_cache
def weights():
    path=Path(__file__).with_name('price_layer_parameters.joblib')
    return joblib.load(path)


def short_evidence(bars,at,side):
    row=signature(bars,at,side)
    if row is None:
        return {}
    p={k:float(weights()[k].predict_proba([row])[0,1]) for k in ('linear','tree')}
    return p if min(p.values())>=.9 else {}
