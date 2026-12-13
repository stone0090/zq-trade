"""Resolve a split ballot by the sustained departure seen in the price series."""
from collections import Counter

from impulse_terminal import detect


def choose_impulse(bars, ballot, incumbent):
    live = detect(bars,*incumbent)
    same_side = incumbent[1]
    options = []
    for (t,side), votes in Counter(ballot.values()).items():
        if votes<2 or side!=same_side or t>=incumbent[0]:
            continue
        impulse = detect(bars,t,side)
        if impulse is None or (live and impulse.impulse<=live.impulse):
            continue
        options.append(impulse)
    if len(options)!=1:
        return incumbent,{}
    i=options[0]
    return (i.at,i.direction),dict(votes=2, impulse=i.impulse,supported_windows=i.windows,remaining=i.remaining)
