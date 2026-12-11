"""One closed clock fact: signed net bodies of the last three bars.

This rolling window is not an inferred launch, a DN grade or eligibility.
Gaps are recorded separately and never counted as candle bodies.
"""
import numpy as np
from .contracts import ModuleResult

FEATURE='last_three_signed_net_bodies_in_prior40_range_units_v1'


def assess(context):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected structure/launch cannot enter clock facts')
    bars=context.dataset['bars'];at=context.at
    if at<40 or len(bars)!=at+1 or context.dataset['cutoff']!=bars[-1]['time']:raise ValueError('Exactly closed prefix and40 prior bars required')
    sign=1 if context.side=='long' else -1
    unit=max(float(np.median([b['High']-b['Low'] for b in bars[at-40:at]])),1e-8)
    start=at-2;body=[float(sign*(b['Close']-b['Open'])) for b in bars[start:at+1]]
    gaps=[float(sign*(bars[i]['Open']-bars[i-1]['Close'])) for i in range(start,at+1)]
    return ModuleResult('dn',context.key,FEATURE,'measured',dict(value=float(sum(body)/unit),bodies=body,gaps=gaps,prior40_unit=unit,rolling_bars=3,launch_certified=False,scope='Three closed bodies only; adverse bodies retain their sign. No gap, future bar, inferred first launch or DN grade.'),dict(bodies=[start,at],normalization=[at-40,at-1])).validate(context)


def append(old,values):
    X=np.asarray(old,dtype=float);v=np.asarray(values,dtype=float)
    if X.ndim!=2 or X.shape[1]!=17 or len(X)==0 or not np.isfinite(X[:,:16]).all() or np.isinf(X).any() or v.shape!=(len(X),) or not np.isfinite(v).all():raise ValueError('Aligned raw17 facts with native optional NaN plus one finite body fact required')
    return np.column_stack((X,v))
