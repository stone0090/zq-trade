"""Locate a demonstrable impulse even when the old output merely uses the terminal bar."""
from market_events_v26 import DEPENDENCIES as BASE
from market_events_v26 import accept as accept_prior, choose as choose_prior, short_evidence
from impulse_terminal import propose

DEPENDENCIES=(*BASE,'market_events_v26.py','impulse_terminal.py')


def choose(bars,points,prior):
    new,facts=choose_prior(bars,points,prior)
    return (new,facts) if new!=prior else propose(bars,points,prior)


def accept(baseline,forecast,facts):
    if 'terminal_impulse' in facts:
        return forecast['grades']['dl']=='C'
    return accept_prior(baseline,forecast,facts)
