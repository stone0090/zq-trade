"""Distinguish a gap outside a defended band from subsequent confirmation."""
from dataclasses import asdict

from boundary_ranges import observations
from market_events_v5 import choose as choose_previous


def choose(bars, candidates, incumbent):
    chosen, evidence = choose_previous(bars,candidates,incumbent)
    if chosen != incumbent:
        return chosen,evidence
    t,side=incumbent
    if observations(bars,t,side):
        return incumbent,{}
    sign=1 if side=='long' else -1
    for first in (t-1,t-2):
        if first < 90 or (first,side) not in candidates:
            continue
        for edge in observations(bars,first,side):
            if edge.kind!='gap_wick' or edge.return_inside is not None:
                continue
            # Clear the entire previous range, including its widest wick.
            high_field = 'High' if sign == 1 else 'Low'
            price=max(sign*b[high_field] for b in bars[first-90:first])
            tail=bars[first:t+1]
            if min(sign*b['Low' if sign==1 else 'High'] for b in tail)>price:
                return (first,side), {'gap':asdict(edge)}
    return incumbent,{}
