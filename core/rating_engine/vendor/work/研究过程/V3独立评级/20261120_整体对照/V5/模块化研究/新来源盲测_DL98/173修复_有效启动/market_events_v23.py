"""Reject borrowing a long count only when two independent range tests agree."""
from pathlib import Path
from functools import lru_cache

import joblib

from counted_membership import at_position
from range_continuity import signature
from market_events_v20 import DEPENDENCIES as SHARED
from market_events_v20 import accept, choose, classifier, short_evidence as prior_short
from scripts.v3_benchmark.v3_entry_events import measure_entry

DEPENDENCIES=(*SHARED,'market_events_v20.py','range_continuity.py','range_continuity_parameters.joblib')


@lru_cache
def model():
    return joblib.load(Path(__file__).with_name('range_continuity_parameters.joblib'))['tree']


def short_evidence(bars,at,side):
    previous=prior_short(bars,at,side)
    if previous:
        return previous
    frame=signature(bars,at,side)
    if frame is None:
        return {}
    move=float(model().predict_proba([frame])[0,1])
    if move<.9:
        return {}
    end=at-int(measure_entry(bars[:at+1],side)['proposal_bars'])
    point=at_position(bars,end,end-89,side)
    if point is None:
        return {}
    absent=float(classifier().predict_proba([point])[0,0])
    return {'continuity':move,'90th':absent} if absent>=.9 else {}
