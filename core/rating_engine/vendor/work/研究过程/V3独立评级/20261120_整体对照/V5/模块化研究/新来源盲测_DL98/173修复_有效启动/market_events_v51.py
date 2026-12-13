"""Combine two independently verified ways a reclaimed range can still be pending."""
from market_events_v48 import DEPENDENCIES as RECLAIM
from market_events_v48 import accept as accept_swing, choose as choose_swing, short_evidence
from market_events_v45 import DEPENDENCIES as PROBE
from market_events_v45 import accept as accept_probe, choose as choose_probe

DEPENDENCIES=tuple(dict.fromkeys((*RECLAIM,*PROBE,'market_events_v48.py','market_events_v45.py')))


def choose(bars,points,incumbent):
    q,facts=choose_swing(bars,points,incumbent)
    return (q,facts) if q!=incumbent else choose_probe(bars,points,incumbent)


def accept(baseline,candidate,facts):
    if 'independent_pending_swing' in facts:
        return accept_swing(baseline,candidate,facts)
    return accept_probe(baseline,candidate,facts)
