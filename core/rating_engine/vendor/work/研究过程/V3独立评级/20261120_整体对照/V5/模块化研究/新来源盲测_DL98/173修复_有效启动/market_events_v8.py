"""Use an independent band formation when the prior launch is fully retraced."""
from dataclasses import asdict

from level_bands import crossed_bands
from market_events_v7 import choose as choose_previous


def choose(bars, candidates, incumbent):
    base, facts = choose_previous(bars,candidates,incumbent)
    if base != incumbent:
        return base,facts
    t,side=incumbent
    sign=1 if side=='long' else -1
    origin=sign * bars[t]['Open']
    if sign * bars[-1]['Close'] >= origin:
        return incumbent,{}
    for bar, other in sorted(candidates,reverse=True):
        if bar <= t:
            break
        if other == side:
            continue
        if max(sign*b['Close'] for b in bars[bar:])>=origin:
            continue
        hold=max(sign*b['Close'] for b in bars[bar:])
        bands=[band for band in crossed_bands(bars,bar,other)
               if band.approach=='from_inside' and band.touches[0]>t
               and hold < min(sign*q for q in band.quotes)]
        if bands:
            return (bar,other), {'origin':sign*origin,'bands':[asdict(b) for b in bands]}
    return incumbent,{}
