"""Independently check whether an already selected bar only confirms a break."""
from dataclasses import asdict

from boundary_ranges import observations
from market_events_v3 import choose as choose_after_failure


def choose(bars, candidates, incumbent):
    chosen, evidence = choose_after_failure(bars, candidates, incumbent)
    if chosen != incumbent:
        return chosen, evidence
    t, side = incumbent
    # Preserve a distinct crossing on the selected bar, including an inner edge.
    if observations(bars, t, side):
        return incumbent, {}
    for first in (t-1, t-2):
        if (first,side) not in candidates:
            continue
        launch = bars[first]
        tail = bars[first+1:t+1]
        # No new high/low and no new close beyond the launch range.
        if any(b['High']>launch['High'] or b['Low']<launch['Low'] for b in tail):
            continue
        surviving = [event for event in observations(bars, first, side)
                     if event.kind.endswith('wick') and event.return_inside is None]
        if surviving:
            return (first,side), {'confirmation': [asdict(e) for e in surviving]}
    return incumbent, {}
