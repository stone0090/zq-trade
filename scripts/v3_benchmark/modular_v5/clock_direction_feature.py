"""Expose candidate direction lost by sign-normalized clock geometry.

This permits a learned direction prior. It is not a long-only trading policy,
a market restriction, or evidence that the training set covers shorts well.
"""
import numpy as np

FEATURE='candidate_direction_long1_short_minus1'


def enrich(coords,original16):
    X=np.asarray(original16)
    if X.ndim!=2 or X.shape!=(len(coords),16) or not np.isfinite(X).all():
        raise ValueError('Aligned finite original16 clock matrix required')
    if any(len(c)!=4 or c[1] not in ('long','short') for c in coords):
        raise ValueError('Original market candidate coordinates and direction required')
    return np.column_stack((X,[1. if c[1]=='long' else -1. for c in coords]))
