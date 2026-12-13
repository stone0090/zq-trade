"""Use the pending side only when a prior accepted impulse was fully erased."""
from impulse_terminal import detect
from swing_break_retest import break_at
from terminal_pullback_side import choose as pending_side


def choose(bars, ballots, incumbent):
    point, evidence = pending_side(bars,ballots,incumbent)
    if point==incumbent:
        return incumbent,{}
    t,side=point
    launch=evidence['impulse_at']
    sign=1 if side=='long' else -1
    high,low = ('High','Low') if sign==1 else ('Low','High')
    for prior in range(launch-3,max(54,t-90),-1):
        prefix=bars[:prior+3]
        outer=break_at(prefix,prior,side)
        if outer is None or detect(bars[:prior+2],prior,side) is None:
            continue
        floor=sign*bars[prior][low]
        if sign*bars[prior][high]<=sign*evidence['top']:
            continue
        erasure=[i+1 for i in range(prior+2,launch-1)
                 if max(sign*bars[i]['Close'],sign*bars[i+1]['Close'])<floor]
        if not erasure:
            continue
        return point,{**evidence,'erased_break':prior,'outer':outer.boundary,'reset_at':erasure[-1]}
    return incumbent,{}
