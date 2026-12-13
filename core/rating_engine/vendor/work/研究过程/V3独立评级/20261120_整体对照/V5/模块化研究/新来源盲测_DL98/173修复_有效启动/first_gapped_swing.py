"""Keep the first breach of a visible swing through subsequent expansion."""
from statistics import median

from swing_break import break_at


def propose(bars,points,incumbent):
    t,side=incumbent
    if t<60:
        return incumbent,{}
    s=1 if side=='long' else -1
    low='Low' if s==1 else 'High'
    high='High' if s==1 else 'Low'
    close=lambda k:s*bars[k]['Close']
    possible=set(points)
    for at in range(t-4,t):
        if (at,side) not in possible or close(at)>close(t):
            continue
        trigger=break_at(bars,at,side)
        if trigger is None:
            continue
        marker=s*trigger.boundary
        unit=median(b['High']-b['Low'] for b in bars[at-32:at])
        if s*(bars[at][low]-bars[at-1][high])<=0 or close(t)>s*bars[at][high]+unit*.25:
            continue
        if min(s*b[low] for b in bars[at+1:t+1])<=marker:
            continue
        if close(at)-close(at-1)<unit or close(t)-close(t-1)>=close(at)-close(at-1):
            continue
        after=break_at(bars,t,side)
        if after is not None and after.pivot<at and s*after.boundary>marker:
            continue
        return (at,side), {'first_swing_break':{'at':at,'following':t,'prior_swing':trigger.pivot,
                                                'boundary':trigger.boundary}}
    return incumbent,{}
