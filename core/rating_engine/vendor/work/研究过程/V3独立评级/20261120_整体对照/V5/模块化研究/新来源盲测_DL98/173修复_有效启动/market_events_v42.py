"""Combine physical separation and independent trading support for a short adjustment."""
from dataclasses import asdict

from detached_range import detached
from fresh_balance import candidate
from market_events_v37 import DEPENDENCIES as BASE
from market_events_v37 import accept, choose, short_evidence as prior

DEPENDENCIES=(*BASE,'market_events_v37.py','fresh_balance.py')


def short_evidence(bars,at,side):
    old=prior(bars,at,side)
    if old:
        return old
    boundaries=candidate(bars,at,side)
    if not boundaries:
        return {}
    path=detached(bars,at,side)
    if not path:
        return {}
    return {'matched_short_range':boundaries,'separation':[asdict(item) for item in path]}
