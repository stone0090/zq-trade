"""Restrict earlier-break recovery to the price area still revisited after the incumbent."""
from held_outer_clock import choose as candidate


def choose(bars, points, incumbent):
    t, side = incumbent
    mark = 'Low' if side == 'long' else 'High'
    sign = 1 if side == 'long' else -1
    if t == len(bars)-1:
        return incumbent, {}
    revisit = min(sign * bar[mark] for bar in bars[t+1:])
    visible = [(i,s) for i,s in points if s==side and sign*bars[i]['Close'] >= revisit]
    point, facts = candidate(bars, visible, incumbent)
    if point != incumbent:
        facts['first_close'] = bars[point[0]]['Close']
        facts['post_incumbent_touch'] = sign * revisit
    return point, facts
