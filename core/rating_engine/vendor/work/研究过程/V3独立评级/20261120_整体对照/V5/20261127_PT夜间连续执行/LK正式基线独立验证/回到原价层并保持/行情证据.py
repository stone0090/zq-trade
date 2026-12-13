"""Distinguish a confirmed return to a prior price layer from a new advance."""
from math import ceil, sqrt
from statistics import median

import numpy as np


def measure(bars, direction, observation, segment):
    if not observation:
        return dict(status='no_contour_window')
    start,end=observation['span']
    anchor=observation.get('low',observation['head'])
    if not start<anchor<end:
        return dict(status='invalid_recovery_anchor')
    phases=segment(bars,(start,end))['segments']
    if not phases:
        return dict(status='no_terminal_layer')
    left,right=phases[-1]
    if not anchor<left<=right==end:
        return dict(status='terminal_layer_does_not_follow_the_pullback')
    unit=median(b['High']-b['Low'] for b in bars[start:end+1])
    if unit<=0:
        return dict(status='no_trading_unit')
    sign=1 if direction=='long' else -1
    mids=[sign*(b['Open']+b['Close'])/2 for b in bars[start:end+1]]
    recent=mids[left-start:]
    center=float(np.median(recent))
    spread=float(np.quantile(recent,.8)-np.quantile(recent,.2))
    retention=len(recent)/(end-anchor)
    prior=mids[:anchor-start]
    minimum=ceil(sqrt(len(recent)))
    best=run=0
    for price in prior:
        run=run+1 if abs(price-center)<=unit else 0
        best=max(best,run)
    same_layer=best>=minimum
    # Narrowness is expressed in actual candle ranges. A new high shelf
    # without a prior sustained price match is a different market fact.
    stable=retention>=.5 and spread<=unit and same_layer
    return dict(status='measured',anchor=anchor,terminal=[left,right],
                terminal_center=sign*center,tail_spread_units=spread/unit,
                retention=retention,prior_sustained_match=best,
                required_prior_match=minimum,stable_return=stable)


def nominate(previous, caption, bars, segment):
    if previous['grades']['dl']!='S' or previous['grades']['lk']!='B':
        return dict(status='outside_B_scope')
    trace=caption['stages'][-1]['trace']
    observation=caption['observed']
    if not observation or trace['sha']!=previous['entry_sha']:
        return dict(status='not_aligned')
    pick=trace['picks'][-1]
    local_absent=not observation['facts']['local_pullback_present']
    raw_supported=pick['raw']=='A' and local_absent
    facts_supported=trace['arms']['facts']=='A' and trace['arms']['shape'] is None
    output=measure(bars,previous['direction'],observation,segment)
    independent=raw_supported or facts_supported
    return dict(**output,raw_supported=raw_supported,facts_supported=facts_supported,
                proposal='A' if independent and output.get('stable_return') else None)
