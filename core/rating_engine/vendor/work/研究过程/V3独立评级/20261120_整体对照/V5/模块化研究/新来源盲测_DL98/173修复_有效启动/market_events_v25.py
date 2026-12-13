"""Use retained first departure and two-scale market evidence for a detached range."""
from detached_range import short_evidence as detached
from market_events_v22 import DEPENDENCIES as ENTRY
from market_events_v22 import accept, choose
from market_events_v23 import DEPENDENCIES as GRADE
from market_events_v23 import short_evidence as prior_short

DEPENDENCIES=tuple(dict.fromkeys((*ENTRY,*GRADE,'market_events_v22.py','market_events_v23.py','detached_range.py')))


def short_evidence(bars,at,side):
    return prior_short(bars,at,side) or detached(bars,at,side)
