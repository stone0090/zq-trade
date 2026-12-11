"""One price-only clock fact: prior consecutive closes beyond its proposal edge.

This is the proposal's historical quantile edge, not a certified PT band. A run
does not certify a release, shoulder, or final assessment endpoint.
"""
import numpy as np


def prior_outside_run(dataset,coord):
    at,side,edge,*_=coord
    if side not in ('long','short') or not 0<=at<len(dataset['bars']):raise ValueError('Closed coordinate and explicit direction required')
    sign=1 if side=='long' else -1
    count=0
    for i in range(at-1,-1,-1):
        if sign*(dataset['bars'][i]['Close']-edge)<0:break
        count+=1
    return count


def enrich(dataset,coords,old):
    old=np.asarray(old)
    if old.ndim!=2 or old.shape!=(len(coords),16) or not np.isfinite(old).all():raise ValueError('Expected aligned frozen16 locator schema')
    return np.column_stack((old,[prior_outside_run(dataset,c) for c in coords]))
