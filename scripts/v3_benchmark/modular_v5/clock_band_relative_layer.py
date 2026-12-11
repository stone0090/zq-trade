"""Controlled removal of the raw-parent upper-quartile proposal filter.

Only the clock's geometric price pool changes. Original proposals stay intact;
new lower-layer peaks/midpoints must pass all unchanged reaction/close/cutoff
tests. This does not certify a new independent parent or PT grade.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from scipy.signal import find_peaks
from .pt_reaction_numeric import proposals as peak_proposals,EPS
from .clock_band_center_candidates import proposals as midpoint_proposals,midpoint_seeds,sequence_at
from . import clock_reaction_price_tie as facts
from .research_runtime_v10 import predict as original_predict


def proposals(context,parent,launch,centers):
    if centers not in ('peak','midpoint'):raise ValueError('Frozen center factor required')
    original=peak_proposals if centers=='peak' else midpoint_proposals;old=original(context,parent,launch)
    if context.side!='long' or parent is None:return old
    start,end=parent;end=min(end,launch-1)
    if end-start<6:return old
    rows=context.dataset['bars'][start:end+1];raw=np.array([[b[k] for b in rows] for k in ('High','Low','Close')]);raw_h,raw_l,raw_c=raw;unit=max(float(np.median(raw_h-raw_l)),1e-8);anchor=float(np.median(raw_c));h,l,c=np.round((raw-anchor)/unit,9)
    peaks=find_peaks(h,prominence=1-EPS)[0];upper=float(np.quantile(c,.75));reached=round((max(b['High'] for b in context.dataset['bars'][launch:])-anchor)/unit,9);result=list(old)
    def append(center,price,seq,kind):
        result.append(dict(center=float(price),band=[float(price-unit/2),float(price+unit/2)],pivots=[int(i+start) for i in seq],reaction_unit=unit,parent=[start,end],launch=launch,
            min_retreat=min(float(min(h[a],h[b])-min(l[a:b+1])) for a,b in zip(seq,seq[1:])),rule=kind,relative_layer_filter='omitted_for_clock_hypotheses_only'))
    # Only the previously filtered center region is added; all above-quartile
    # peak/midpoint proposals are exactly the already completed control pool.
    for peak in peaks:
        center=float(h[peak])
        if center>=upper-EPS:continue
        seq=sequence_at(center,h,l,c,peaks,float('-inf'),reached)
        if seq:append(center,float(raw_h[peak]),seq,'same_peak_geometry_without_raw_parent_quartile_v1')
    if centers=='midpoint':
        represented=[set(r['pivots']) for r in result]
        for center in midpoint_seeds(h[peaks]):
            if center>=upper-EPS:continue
            seq=sequence_at(center,h,l,c,peaks,float('-inf'),reached)
            if not seq:continue
            group={int(i+start) for i in seq}
            if any(len(group&known)>=3 for known in represented):continue
            append(center,anchor+center*unit,seq,'same_midpoint_geometry_without_raw_parent_quartile_v1');represented.append(group)
    return result


@contextmanager
def candidate_scope(centers):
    def selected(context,parent,launch):return proposals(context,parent,launch,centers)
    with patch.object(facts,'proposals',selected):yield


def predict(snapshot,bundle,centers):
    with candidate_scope(centers):return original_predict(snapshot,bundle)
