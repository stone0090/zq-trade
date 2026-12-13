"""Recover a same-side departure only when its prior launch body was erased."""
from market_events_v55 import DEPENDENCIES as BASE
from market_events_v55 import accept as keep, choose as prior, short_evidence
from resumption_outer import propose

DEPENDENCIES=(*BASE,'market_events_v55.py','resumption_outer.py')


def choose(bars,points,incumbent):
    q,facts=prior(bars,points,incumbent)
    return (q,facts) if q!=incumbent else propose(bars,points,incumbent)


def accept(baseline,result,facts):
    if 'restarted_outer' in facts:
        return result['grades']['dl']=='C'
    return keep(baseline,result,facts)
