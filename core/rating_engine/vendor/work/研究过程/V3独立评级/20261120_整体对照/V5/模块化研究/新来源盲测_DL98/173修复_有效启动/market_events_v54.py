"""Use exact external swing breaks and distinct pending states in one candidate."""
from market_events_v49 import DEPENDENCIES as SWING
from market_events_v49 import accept as check_swing, choose as choose_swing
from market_events_v51 import DEPENDENCIES as PENDING
from market_events_v51 import accept as check_pending, choose as choose_pending, short_evidence

DEPENDENCIES=tuple(dict.fromkeys((*SWING,*PENDING,'market_events_v49.py','market_events_v51.py')))


def choose(bars,points,previous):
    q,facts=choose_pending(bars,points,previous)
    if 'independent_pending_swing' in facts or 'pending_after_reclaim' in facts:
        return q,facts
    alternative,seen=choose_swing(bars,points,previous)
    return (alternative,seen) if 'swing_break' in seen else (q,facts)


def accept(baseline,candidate,facts):
    if 'swing_break' in facts:
        return check_swing(baseline,candidate,facts)
    return check_pending(baseline,candidate,facts)
