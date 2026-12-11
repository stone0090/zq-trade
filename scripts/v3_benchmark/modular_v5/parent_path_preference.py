"""Original linear parent utility with only a named48 factual path appended."""
import numpy as np
from .parent_pairwise import design
from .parent_boundary_path import measure


def features(context,pool):
    if context.parent is not None or context.launch is not None:raise ValueError('Blank market assessment context required')
    rows=[]
    for span,old in design(context,pool):
        if len(old)!=22:raise ValueError('Original22 parent descriptor required')
        result=measure(context,span)
        rows.append((span,np.r_[old,result.facts['vector']]))
    return rows


def rank_rows(rows,head):
    if not rows:return dict(chosen=None,order=[],independence_verified=False)
    values=np.asarray([v for _,v in rows],dtype=float)
    if values.ndim!=2 or values.shape[1]!=head.n_features_in_ or not np.isfinite(values).all():raise ValueError('Finite named-schema candidate features required')
    if not np.array_equal(head.classes_,[False,True]):raise ValueError('Boolean parent preference head required')
    scaler,clf=head;unit=clf.coef_[0]/scaler.scale_;scores=values@unit
    if not np.isfinite(scores).all():raise ValueError('Finite linear utilities required')
    order=np.argsort(-scores,kind='stable')
    return dict(chosen=rows[int(order[0])][0],order=[dict(span=rows[int(i)][0],utility=float(scores[i])) for i in order],independence_verified=False)


def rank(context,pool,head):
    if head.n_features_in_!=70:raise ValueError('Original22 plus named48 path model required')
    return rank_rows(features(context,pool),head)
