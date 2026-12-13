"""Test absence of release within the current market LK window."""
from statistics import median


def contains_renewed_trade(bars, span, side, early=24, hold=4):
    """Observe real body acceptance above a prior local closing range."""
    a,b=span
    quotes=bars[a:b+1]
    direction=1 if side=='long' else -1
    for i in range(early,len(quotes)-hold+1):
        history=quotes[i-early:i]
        before=max(direction*q['Close'] for q in history)
        unit=median(q['High']-q['Low'] for q in history)
        if unit<=0:
            continue
        block=quotes[i:i+hold]
        if direction*block[0]['Open']>=before or direction*block[0]['Close']<=before:
            continue
        subsequent=block[1:]
        if not all(min(direction*z['Open'],direction*z['Close'])>before for z in subsequent):
            continue
        if min(direction*z['Close'] for z in subsequent)>=before+unit:
            return dict(level=before,unit=unit,cross=a+i,expiration=a+i+hold-1,
                        held_closes=[q['Close'] for q in block])
    return None


def assess(bars, side, read, proposals, observed_span, launch, shared_parent, protect=True):
    """Retain the original score threshold and require complete candidate coverage."""
    span=read['window']
    if not span or not observed_span or not shared_parent:
        return None
    first,last=observed_span
    if first!=shared_parent[0] or not max(span[0],launch-200)<=first<=last==launch-1<=span[1]:
        return None
    choices=[(a,b,q) for a,b,q in proposals if first<=a<=b<=last]
    if not choices:
        return None
    best=max(choices,key=lambda q:q[2])
    if best[2]>.5:
        return None
    keep=contains_renewed_trade(bars,observed_span,side) if protect else None
    return dict(span=observed_span,release=best,protection=keep,proposal=None if keep else '1st')
