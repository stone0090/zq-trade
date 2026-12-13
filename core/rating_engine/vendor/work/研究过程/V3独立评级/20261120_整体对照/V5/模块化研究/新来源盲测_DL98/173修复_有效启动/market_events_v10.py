"""Reassess the opposite side only when it has a separately short adjustment."""
from market_events_v9 import DEPENDENCIES as SHARED
from market_events_v9 import choose

DEPENDENCIES = (*SHARED, 'market_events_v9.py')


def accept(baseline, candidate, evidence):
    # A reversal within a surviving large structure is competing timing
    # evidence. A short new adjustment can invalidate reuse of the old entry.
    return 'old_band' not in evidence or candidate['grades']['dl'] == 'C'
