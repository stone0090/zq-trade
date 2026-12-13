"""Keep an opposite-side pending direction only after a full, independent swing reclaim."""
from statistics import median

from market_events_v42 import DEPENDENCIES as BASE
from market_events_v42 import accept as keep, choose as prior, short_evidence
from impulse_terminal import detect
from swing_pending_relative import pending

DEPENDENCIES=(*BASE,'market_events_v42.py','swing_pending_relative.py','swing_reclaim.py')


def choose(bars,points,incumbent):
    q,facts=prior(bars,points,incumbent)
    if q!=incumbent:
        return q,facts
    t,side=incumbent
    cutoff=len(bars)-1
    other='short' if side=='long' else 'long'
    if (cutoff,other) not in points or detect(bars,cutoff,side) is not None:
        return incumbent,{}
    proof=pending(bars,other)
    if not proof or pending(bars,side):
        return incumbent,{}
    s=1 if side=='long' else -1
    if t<cutoff and s*bars[cutoff]['Close']>=s*bars[t]['Open']:
        if t>=proof['prior_trough']:
            return incumbent,{}
        field='Low' if s==1 else 'High'
        unit=median(b['High']-b['Low'] for b in bars[-33:-1])
        current=min(s*b[field] for b in bars[proof['prior_trough']:])
        if current<=s*bars[t]['Close']+unit:
            return incumbent,{}
    return (cutoff,other),{'independent_pending_swing':proof}


def accept(baseline,candidate,facts):
    if 'independent_pending_swing' in facts:
        return baseline['grades']['dl']=='S' and candidate['grades']['dl']=='C'
    return keep(baseline,candidate,facts)
