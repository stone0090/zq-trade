"""Numerically stable geometry for the newly added reaction proposals only.

Keep the old candidate prefix, physical feature extractors and all fitted models.
The dimensionless grid/tolerance is numerical precision, not a trading threshold.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from scipy.signal import find_peaks
from . import pt_reaction_candidates as original,pt_retained_body

EPS=1e-9


def proposals(context,parent,launch):
    if context.side!='long':return []
    if not 1<=launch<=context.at:raise ValueError('Closed launch hypothesis required')
    if parent is None:return []
    start,end=parent
    if not 0<=start<=end<=context.at:raise ValueError('Parent outside assessment prefix')
    end=min(end,launch-1)
    if end-start<6:return []
    bars=context.dataset['bars'];rows=bars[start:end+1];raw=np.array([[b[k] for b in rows] for k in ('High','Low','Close')]);raw_h,raw_l,raw_c=raw
    unit=max(float(np.median(raw_h-raw_l)),1e-8);anchor=float(np.median(raw_c));h,l,c=np.round((raw-anchor)/unit,9)
    peaks=find_peaks(h,prominence=1-EPS)[0];upper=float(np.quantile(c,.75));reached=round((max(b['High'] for b in bars[launch:])-anchor)/unit,9);choices=[]
    for peak in peaks:
        top=h[peak];lower,higher=float(top-.5),float(top+.5)
        if top<upper-EPS or lower>reached+EPS:continue
        previous=np.flatnonzero(c>higher+EPS);last=int(previous[-1]) if len(previous) else -1;sequence=[]
        for i in [int(i) for i in peaks if i>last and lower-EPS<=h[i]<=higher+EPS]:
            if not sequence:sequence.append(i);continue
            j=sequence[-1]
            if np.any(h[j+1:i]<lower-EPS) and min(l[j:i+1])<=lower-2+EPS:sequence.append(i)
            elif h[i]>h[j]+EPS:sequence[-1]=i
        if len(sequence)<3:continue
        j=sequence[-1]
        if not np.any(h[j+1:]<lower-EPS) or min(l[j:])>lower-2+EPS:continue
        center=float(raw_h[peak]);depths=[float(min(h[a],h[b])-min(l[a:b+1])) for a,b in zip(sequence,sequence[1:])]
        choices.append(dict(center=center,band=[center-unit/2,center+unit/2],pivots=[i+start for i in sequence],reaction_unit=unit,parent=[start,end],launch=launch,
            min_retreat=min(depths),rule='frozen_geometry_numeric_grid1e-9units_v2'))
    return choices


@contextmanager
def candidate_scope():
    with patch.object(original,'proposals',proposals):yield


def review(ds,at,side,grades,head,stop_heads,pool='reaction',enabled=True,band_mode='candidate',close_tolerance=0):
    with candidate_scope():return pt_retained_body.review(ds,at,side,grades,head,stop_heads,pool,enabled,band_mode,close_tolerance)


def predict(snapshot,bundle,pool='reaction'):
    with candidate_scope():return pt_retained_body.predict(snapshot,bundle,pool)
