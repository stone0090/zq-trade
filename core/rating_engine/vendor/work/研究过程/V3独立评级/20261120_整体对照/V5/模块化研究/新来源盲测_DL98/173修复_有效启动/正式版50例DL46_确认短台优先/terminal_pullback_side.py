"""Choose the side of a still-held recent impulse when the cutoff is a pullback."""
from impulse_terminal import detect


def choose(bars, ballots, incumbent):
    end, side = incumbent
    if end!=len(bars)-1:
        return incumbent,{}
    other = 'short' if side=='long' else 'long'
    if (end,other) not in ballots.values():
        return incumbent,{}
    sign = 1 if other=='long' else -1
    high,low = ('High','Low') if sign==1 else ('Low','High')
    close=sign*bars[-1]['Close']
    if any(detect(bars,i,side) for i in range(end-8,end+1)):
        return incumbent,{}
    for t in range(end-2,end-9,-1):
        early = detect(bars[:t+2],t,other)
        if not early:
            continue
        floor=sign*bars[t-1][low]
        summit=max(sign*b[high] for b in bars[t:t+2])
        if min(sign*b[low] for b in bars[t+2:])<=floor:
            continue
        if 2*close>floor+summit and close<sign*early.level:
            return (end,other),dict(impulse_at=t, prior_floor=sign*floor,top=sign*summit, level=early.level)
    return incumbent,{}
