"""Keep the actual initial breach if a later expansion does not cross a new swing."""
from market_events_v54 import DEPENDENCIES as BASE
from market_events_v54 import accept, choose as previous, short_evidence
from first_gapped_swing import propose

DEPENDENCIES=tuple(dict.fromkeys((*BASE,'market_events_v54.py','first_gapped_swing.py','swing_break.py','swing_reclaim.py')))


def choose(bars,points,incumbent):
    q,facts=previous(bars,points,incumbent)
    return (q,facts) if q!=incumbent else propose(bars,points,incumbent)
