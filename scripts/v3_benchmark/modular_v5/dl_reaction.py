"""Repeated price reactions around the prospective 90-bar boundary.

This measures current-band continuity; it does not certify an independent
structure or infer a DL grade merely from the age of a price touch.
"""
import numpy as np
from .contracts import ModuleResult

FEATURES=('first_completed_age','completed_count','old_completed_count',
          'head_completed_count','tail_completed_count','old_touch_fraction',
          'head_touch_fraction','tail_touch_fraction','old_body_cross_up',
          'old_body_cross_down','post_boundary_above_fraction','post_boundary_below_fraction')


def measure(context, end):
    if not 0<=end<=context.at:raise ValueError('Invalid accumulation cutoff')
    if context.launch is not None and end>=context.launch:raise ValueError('Launch inside accumulation facts')
    if end<121:
        return ModuleResult('dl',context.key,'dl_band_reactions_v1','missing_evidence',
                            {'vector':[0.]*len(FEATURES)},{}).validate(context)
    sign=1 if context.side=='long' else -1;bars=context.dataset['bars'][:end+1]
    c=sign*np.asarray([b['Close'] for b in bars]);o=sign*np.asarray([b['Open'] for b in bars])
    high=sign*np.asarray([b['High' if sign==1 else 'Low'] for b in bars])
    low=sign*np.asarray([b['Low' if sign==1 else 'High'] for b in bars])
    unit=max(float(np.median((high-low)[end-89:end+1])),1e-8)
    roof=float(np.quantile(high[end-31:end+1],.9));floor=float(np.quantile(low[end-31:end+1],.1))
    boundary=end-89;start=max(0,boundary-90);a=roof-unit*.5;b=roof+unit*.5
    # A wick touch may begin a test. Only a subsequent close one range below
    # the band completes it, and a fresh return is needed for another test.
    touch=(high>=a)&(low<=b);pending=None;completed=[]
    for i in range(start,end+1):
        if pending is None:
            if touch[i]:pending=i
        elif c[i]<=a-unit:
            completed.append([pending,i]);pending=None
    masks=[np.arange(start,boundary),np.arange(boundary,boundary+16),np.arange(end-15,end+1)]
    counts=[sum(s<=x[0]<=t for x in completed) for s,t in [(start,boundary-1),(boundary,boundary+15),(end-15,end)]]
    facts=dict(first_completed_age=(end-completed[0][0]+1)/90 if completed else 0.,
        completed_count=float(len(completed)),old_completed_count=float(counts[0]),
        head_completed_count=float(counts[1]),tail_completed_count=float(counts[2]),
        old_touch_fraction=float(np.mean(touch[masks[0]])),head_touch_fraction=float(np.mean(touch[masks[1]])),
        tail_touch_fraction=float(np.mean(touch[masks[2]])),
        old_body_cross_up=float(np.sum((o[start:boundary]<a)&(c[start:boundary]>b))),
        old_body_cross_down=float(np.sum((o[start:boundary]>b)&(c[start:boundary]<a))),
        post_boundary_above_fraction=float(np.mean(c[boundary:end+1]>b+unit)),
        post_boundary_below_fraction=float(np.mean(c[boundary:end+1]<floor-unit)))
    facts.update(vector=[facts[k] for k in FEATURES],band=[a,b],completed=completed,pending=pending,
                 independence_verified=False)
    return ModuleResult('dl',context.key,'dl_band_reactions_v1','measured',facts,
                        dict(search=[start,end],prospective_90=[boundary,end],band_source=[end-31,end])).validate(context)
