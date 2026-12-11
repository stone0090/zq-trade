"""Pairwise parent preferences over a supplied market-only candidate pool.

Mean symmetric win probability generalizes linear utility ranking. It does
not certify that the selected interval is an independent accumulation range.
No reference coordinate, grade or case identity is accepted by this module.
"""
import numpy as np
from .parent_pairwise import design


def strengths(values,head):
    values=np.asarray(values,dtype=float)
    if values.ndim!=2 or not len(values) or not np.isfinite(values).all():
        raise ValueError('Finite observed candidate feature matrix required')
    if values.shape[1]!=head.n_features_in_:
        raise ValueError('Parent pairwise feature schema mismatch')
    if not np.array_equal(head.classes_,[False,True]):
        raise ValueError('Boolean pairwise preference classifier required')
    size=len(values)
    if size==1:return np.array([.5])
    differences=values[:,None,:]-values[None,:,:]
    probabilities=head.predict_proba(differences.reshape(-1,values.shape[1]))[:,1].reshape(size,size)
    if not np.isfinite(probabilities).all() or np.any((probabilities<0)|(probabilities>1)):
        raise ValueError('Invalid pairwise preference probabilities')
    symmetric=(probabilities+1.-probabilities.T)/2.
    np.fill_diagonal(symmetric,.5)
    return symmetric.mean(axis=1)


def rank(context,pool,head):
    rows=design(context,pool)
    if not rows:return dict(chosen=None,order=[],independence_verified=False)
    scores=strengths([v for _,v in rows],head)
    order=np.argsort(-scores,kind='stable')
    return dict(chosen=rows[int(order[0])][0],
        order=[dict(span=rows[int(i)][0],mean_pairwise_win=float(scores[i])) for i in order],
        independence_verified=False)
