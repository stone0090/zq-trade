"""Re-evaluate a selected break only after its prior support is demonstrably lost."""
from dataclasses import asdict

from boundary_visits import crossed_levels
from market_events_v4 import choose as choose_confirmed


def choose(bars, candidates, incumbent):
    chosen, evidence = choose_confirmed(bars, candidates, incumbent)
    if chosen != incumbent:
        return chosen, evidence
    t, side = incumbent
    if t >= len(bars)-2:
        return incumbent, {}
    origin = [event for event in crossed_levels(bars,t,side) if event.approach=='from_inside']
    if not origin:
        return incumbent, {}
    sign = 1 if side=='long' else -1
    # Retain the original entry if any of its supported quotes still held.
    edge = min(sign * event.edge for event in origin)
    first_loss = next((i+1 for i in range(t+1,len(bars)-1)
                       if sign * bars[i]['Close'] < edge and sign * bars[i+1]['Close'] < edge),
                      None)
    if first_loss is None:
        return incumbent, {}
    for bar, other in sorted(candidates,reverse=True):
        if bar<=first_loss:
            break
        if other == side:
            continue
        hold = min(-sign * b['Close'] for b in bars[bar:])
        usable = [event for event in crossed_levels(bars,bar,other)
                  if event.approach=='from_inside' and event.first_test>first_loss
                  and hold>-sign*event.edge]
        if usable:
            return (bar,other), {'invalidated':first_loss,'old_edge':sign*edge,
                                 'new': [asdict(event) for event in usable]}
    return incumbent, {}
