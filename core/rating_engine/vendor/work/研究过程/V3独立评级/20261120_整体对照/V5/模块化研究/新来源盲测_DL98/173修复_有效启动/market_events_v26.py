"""Keep a real terminal extension or rejection when comparing a prior launch."""
from statistics import median

from market_events_v25 import DEPENDENCIES as SHARED
from market_events_v25 import accept as accept_base, choose as choose_base, short_evidence
from terminal_launch import propose

DEPENDENCIES=(*SHARED,'market_events_v25.py','terminal_launch.py')


def choose(bars,candidates,incumbent):
    old,evidence=choose_base(bars,candidates,incumbent)
    if old!=incumbent:
        return old,evidence
    point,details=propose(bars,candidates,incumbent)
    if point==incumbent:
        return point,details
    t,side=point
    sign=1 if side=='long' else -1
    best='High' if sign==1 else 'Low'
    terminal=bars[-1]
    if side==incumbent[1]:
        if sign*terminal['Close']>sign*bars[t][best]:
            return incumbent,{}
    else:
        history=[sign*b[best] for b in bars[t:-1]]
        unit=median(b['High']-b['Low'] for b in bars[-33:-1])
        end=sign*terminal[best]
        terminal_close=sign*terminal['Close']
        if end>max(history) and end-terminal_close>=unit:
            return incumbent,{}
    return point,details


def accept(baseline,candidate,evidence):
    if 'terminal_launch' in evidence:
        return candidate['grades']['dl']=='C'
    return accept_base(baseline,candidate,evidence)
