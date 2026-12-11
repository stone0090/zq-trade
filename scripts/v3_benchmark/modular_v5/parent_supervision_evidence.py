"""FITTING/SCORING ONLY: documented scope rejection is not an unknown window.

Reference coordinates are deliberately excluded from every runtime rank API.
These labels describe the whole DL parent scope, not a suffix's LK quality.
"""
from .parent_pairwise import hit


def label(span,reference,explicit_bad_starts):
    start,end=span
    if type(start)!=int or type(end)!=int or not 0<=start<end:raise ValueError('Integer candidate bounds required')
    a,b=reference['start'],reference['end']
    if not 0<=a<b:raise ValueError('Ordered existing reference bounds required')
    bad=[]
    for value in explicit_bad_starts:
        if type(value)!=int or not 0<=value<b:raise ValueError('Documented bad start inside reference clock required')
        # Do not spread a rejection across nearby starts. The old ±3 end and
        # 90-bar class are retained only to align the same closed right edge.
        if start==value and abs(end-b)<=3 and (end-start+1>=90)==(b-value+1>=90):bad.append([value,b])
    canonical=hit(span,reference)
    if bad:state='explicit_negative';reason='exact_documented_bad_start_same_end_and_duration_class'
    elif canonical:state='registered_positive';reason='existing_registered_parent_tolerance'
    else:state='unknown';reason='no_positive_or_explicit_rejection_evidence'
    return dict(label=state,canonical_hit=bool(canonical),rejection_spans=bad,reason=reason,scope='Whole DL-parent scope only; not a downstream LK/PT grade or teacher-certified label')
