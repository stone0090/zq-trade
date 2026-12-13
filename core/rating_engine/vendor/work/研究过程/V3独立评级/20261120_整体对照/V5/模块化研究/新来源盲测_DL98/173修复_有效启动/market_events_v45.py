"""Allow a held first release to become a pending direction after a failed further push."""
from market_events_v42 import DEPENDENCIES as BASE
from market_events_v42 import accept as accept_prior, choose as prior, short_evidence
from outer_launch_protected import propose

DEPENDENCIES=(*BASE,'market_events_v42.py','outer_launch_protected.py')


def choose(bars,points,incumbent):
    q,facts=prior(bars,points,incumbent)
    if q!=incumbent:
        return q,facts
    q,facts=propose(bars,points,incumbent)
    if q==incumbent:
        return q,facts
    t,side=q
    end=len(bars)-1
    if side==incumbent[1] or (end,side) not in points or end-t<3:
        return q,facts
    sign=1 if side=='long' else -1
    edge=sign*facts['live_outer_release']['edge']
    origin=sign*bars[t]['Close']
    peak_field='High' if sign==1 else 'Low'
    origin_tip=sign*bars[t][peak_field]
    later=[sign*b['Close'] for b in bars[t+1:end]]
    last=sign*bars[-1]['Close']
    if later and max(later)>origin_tip and edge<=last<origin:
        facts['pending_after_reclaim']={'at':end,'origin':t,'erased_progress':float(max(later)-last)}
        return (end,side),facts
    return q,facts


def accept(baseline,candidate,facts):
    if 'live_outer_release' in facts:
        return candidate['grades']['dl']=='C'
    return accept_prior(baseline,candidate,facts)
