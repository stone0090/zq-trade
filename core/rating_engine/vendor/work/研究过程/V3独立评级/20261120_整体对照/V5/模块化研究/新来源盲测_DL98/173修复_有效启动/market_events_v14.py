"""Resolve a terminal continuation through the same previously broken band."""
import numpy as np

from band_paths import features
from market_events_v9 import parameters
from market_events_v10 import DEPENDENCIES as SHARED
from market_events_v10 import accept as accept_reversal
from market_events_v10 import choose as choose_reversal

DEPENDENCIES = (*SHARED,'market_events_v10.py')


def top_band(bars, at, side):
    tracks,x=features(bars,at,side)
    if not tracks:
        return None
    mu, scale, coef=parameters()
    return tracks[int(np.argmax(((x[:,:10]-mu)/scale) @ coef))]


def choose(bars, candidates, incumbent):
    present, facts = choose_reversal(bars,candidates,incumbent)
    if present != incumbent:
        return present,facts
    t,side=incumbent
    if t != len(bars)-1 or top_band(bars,t,side) is not None:
        return incumbent,{}
    matches=[]
    for at in (t-1,t-2):
        for direction in ('long','short'):
            if (at,direction) not in candidates:
                continue
            band=top_band(bars,at,direction)
            if band is None or any(v!=1 for v in band.closes):
                continue
            sign=band.orientation
            edge=max(sign*q for q in band.interval)
            # A wick back into the band is a current retest, a distinct
            # observation from continued acceptance outside the prior range.
            far_field='Low' if sign==1 else 'High'
            if min(sign*b[far_field] for b in bars[at+1:])<=edge:
                continue
            if sign*bars[at]['Close']<=max(edge,sign*bars[at]['Open']):
                continue
            # The final bar remains beyond the established band but its close
            # is inside the launch candle, so it does not complete a fresh break.
            outward=sign*bars[at]['High' if sign==1 else 'Low']
            if max(sign*b['Close'] for b in bars[at+1:])>outward:
                continue
            matches.append(((at,direction),band))
    if len(matches)!=1:
        return incumbent,{}
    pt,band=matches[0]
    return pt,{'continued_band':band.interval,'tests':band.tests}


def accept(baseline,candidate,evidence):
    if 'continued_band' in evidence:
        return candidate['grades']['dl']=='C'
    return accept_reversal(baseline,candidate,evidence)
