"""Recognize a confirmed earlier launch when the later selection has no launch of its own."""
from impulse_terminal import detect
from swing_break_retest import break_at


def choose(bars, ballots, incumbent):
    t,side=incumbent
    prefix=bars[:t+4]
    late_edge = break_at(prefix,t,side)
    if detect(prefix,t,side):
        return incumbent,{}
    signs={'long':1,'short':-1}
    options=[]
    observed=set(ballots.values())
    for a,s in observed:
        if a+4>t or s==side:
            continue
        early=bars[:a+4]
        impulse=detect(early,a,s)
        edge=break_at(early,a,s)
        if (not impulse or not edge or len(impulse.windows)!=4
                or late_edge and late_edge.cleared>=edge.cleared):
            continue
        sign=signs[s]
        # Confirmed support must predate the departure; the current opposite
        # excursion is relevant only if the original advance was actually erased.
        if sign*(bars[-1]['Close']-edge.boundary)>=0:
            continue
        options.append((impulse,(a,s),edge))
    if len(options)!=1:
        return incumbent,{}
    impulse, point, edge=options[0]
    return point,dict(impulse=impulse.impulse, edge=edge.boundary, accepted_windows=impulse.windows)
