"""Retain the clock of a defended swing break through a minor price retest."""
from market_events_v45 import DEPENDENCIES as BASE
from market_events_v45 import accept as keep, choose as existing, short_evidence
from market_events_v42 import choose as core
from swing_break_retest import propose

DEPENDENCIES=(*BASE,'market_events_v45.py','swing_break_retest.py','swing_reclaim.py')


def choose(bars,points,incumbent):
    q,facts=core(bars,points,incumbent)
    if q!=incumbent:
        return q,facts
    q,facts=propose(bars,points,incumbent)
    return (q,facts) if q!=incumbent else existing(bars,points,incumbent)


def accept(baseline,candidate,facts):
    if 'swing_break' in facts:
        return candidate['grades']['dl']=='C'
    return keep(baseline,candidate,facts)
