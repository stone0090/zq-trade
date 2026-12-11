"""Observe adverse, unretested full-range gaps inside a machine parent.

A physical price discontinuity is evidence for a possible boundary, not proof
of an independent accumulation structure. The deterministic largest-gap choice
is an explicit research policy and has no teacher-rule status.
"""
import numpy as np
from .contracts import ModuleResult

VERSION='parent_adverse_unfilled_full_gap_v1'


def measure(context, measurement_end):
    if context.parent is None:
        return ModuleResult('dl',context.key,VERSION,'missing_evidence',
                            dict(reason='missing_machine_parent'),{}).validate(context)
    start,end=context.parent
    if context.launch is not None or not start<=measurement_end<=end:
        raise ValueError('Explicit closed measurement end inside machine parent required')
    rows=context.dataset['bars'][start:measurement_end+1]
    if context.side=='long':
        high=np.asarray([b['High'] for b in rows]);low=np.asarray([b['Low'] for b in rows])
    else:
        high=-np.asarray([b['Low'] for b in rows]);low=-np.asarray([b['High'] for b in rows])
    suffix=np.maximum.accumulate(high[::-1])[::-1]
    unit=max(float(np.median(high-low)),1e-8)
    gaps=[]
    for i in range(1,len(rows)):
        if high[i]>=low[i-1]:continue
        gaps.append(dict(bar=start+i,previous_directed_low=float(low[i-1]),
                         current_directed_high=float(high[i]),
                         gap_over_unit=float((low[i-1]-high[i])/unit),
                         later_directed_high=float(suffix[i]),
                         fully_retested=bool(suffix[i]>=low[i-1]),
                         remaining_closed_bars=len(rows)-i))
    open_gaps=[g for g in gaps if not g['fully_retested']]
    preferred=max(open_gaps,key=lambda g:(g['gap_over_unit'],g['bar'])) if open_gaps else None
    pool=[list(context.parent),*[[g['bar'],end] for g in open_gaps]]
    return ModuleResult('dl',context.key,VERSION,'measured',
        dict(full_adverse_gaps=gaps,unfilled_gaps=open_gaps,candidates=pool,
             preferred=None if preferred is None else [preferred['bar'],end],
             unit=unit,scope='Largest unfilled adverse full-range gap is an unvalidated boundary policy; no DL grade.'),
        dict(parent=list(context.parent),measurement=[start,measurement_end])).validate(context)


def choose(result, rear=None):
    if result.status!='measured':return None,'missing_parent'
    original=result.spans['parent'];preferred=result.facts['preferred']
    if preferred is None:return original,'no_unfilled_adverse_gap'
    if rear is not None and not preferred[0]<rear[0]<=rear[1]<=preferred[1]:
        return original,'rear_not_contained'
    return preferred,'largest_unfilled_adverse_gap'
