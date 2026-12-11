"""Append unrepresented geometric reaction groups at feasible band centers.

Frozen peak-centered proposals stay intact. Midpoints of two market peak
prices can cover a group that no peak-centered fixed-width band can cover.
The same prominence, retreat, closing reset, cutoff and reach tests apply.
This module proposes price hypotheses; it never assigns a PT grade.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from scipy.signal import find_peaks
from . import clock_reaction_price_tie as clock_facts
from .pt_reaction_numeric import proposals as original_proposals,EPS
from .research_runtime_v10 import predict as original_predict


def midpoint_seeds(normalized_prices):
    prices=sorted(set(map(float,normalized_prices)));anchors=set(prices);seeds={}
    for i,a in enumerate(prices):
        for b in prices[i+1:]:
            if b-a>1+EPS:break
            center=round((a+b)/2,9)
            if center in anchors:continue
            seeds.setdefault(center,(a,b))
    return sorted(seeds)


def sequence_at(center,h,l,c,peaks,upper,reached):
    lower,higher=center-.5,center+.5
    if center<upper-EPS or lower>reached+EPS:return []
    eligible=[int(i) for i in peaks if lower-EPS<=h[i]<=higher+EPS]
    if len(eligible)<3:return []
    previous=np.flatnonzero(c>higher+EPS);last=int(previous[-1]) if len(previous) else -1;sequence=[]
    for i in eligible:
        if i<=last:continue
        if not sequence:sequence.append(i);continue
        j=sequence[-1]
        if np.any(h[j+1:i]<lower-EPS) and min(l[j:i+1])<=lower-2+EPS:sequence.append(i)
        elif h[i]>h[j]+EPS:sequence[-1]=i
    if len(sequence)<3:return []
    j=sequence[-1]
    if not np.any(h[j+1:]<lower-EPS) or min(l[j:])>lower-2+EPS:return []
    return sequence


def proposals(context,parent,launch):
    old=original_proposals(context,parent,launch)
    if context.side!='long' or parent is None:return old
    start,end=parent;end=min(end,launch-1)
    if end-start<6:return old
    bars=context.dataset['bars'];rows=bars[start:end+1];raw=np.array([[b[k] for b in rows] for k in ('High','Low','Close')]);raw_h,raw_l,raw_c=raw
    unit=max(float(np.median(raw_h-raw_l)),1e-8);anchor=float(np.median(raw_c));h,l,c=np.round((raw-anchor)/unit,9);peaks=find_peaks(h,prominence=1-EPS)[0]
    upper=float(np.quantile(c,.75));reached=round((max(b['High'] for b in bars[launch:])-anchor)/unit,9);result=list(old);represented=[set(r['pivots']) for r in old]
    for center in midpoint_seeds(h[peaks]):
        seq=sequence_at(center,h,l,c,peaks,upper,reached)
        if not seq:continue
        absolute=[int(i+start) for i in seq];group=set(absolute)
        # An already represented triple is the same geometric object for this
        # pool. Do not densely add centers around a group already observed.
        if any(len(group&known)>=3 for known in represented):continue
        price=float(anchor+center*unit);depths=[float(min(h[a],h[b])-min(l[a:b+1])) for a,b in zip(seq,seq[1:])]
        result.append(dict(center=price,band=[price-unit/2,price+unit/2],pivots=absolute,reaction_unit=unit,parent=[start,end],launch=launch,
            min_retreat=min(depths),rule='same_geometry_midpoint_seed_unrepresented_triple_v1',center_source='midpoint_of_two_normalized_market_peak_prices'))
        represented.append(group)
    return result


@contextmanager
def candidate_scope():
    # Only the clock fact opts in. The recipe9 PT rating pool stays pinned.
    with patch.object(clock_facts,'proposals',proposals):yield


def predict(snapshot,bundle):
    with candidate_scope():return original_predict(snapshot,bundle)
