"""Market parent ranking by mean antisymmetric pairwise decision margin.

Scores are uncalibrated preferences, not probabilities or accumulation proof.
Batching bounds inference memory without dropping any pair from the mean.
"""
import numpy as np
from .parent_pairwise import design


def strengths(values,head,batch_rows=8):
    values=np.asarray(values,dtype=float)
    if values.ndim!=2 or not len(values) or not np.isfinite(values).all():raise ValueError('Finite candidate feature matrix required')
    if values.shape[1]!=head.n_features_in_ or not np.array_equal(head.classes_,[False,True]):raise ValueError('Original schema and Boolean preference model required')
    if not isinstance(batch_rows,int) or batch_rows<1:raise ValueError('Positive batch row count required')
    size=len(values)
    if size==1:return np.zeros(1)
    margin=np.empty((size,size))
    for start in range(0,size,batch_rows):
        end=min(start+batch_rows,size);differences=values[start:end,None,:]-values[None,:,:];scores=np.asarray(head.decision_function(differences.reshape(-1,values.shape[1])))
        if scores.shape!=((end-start)*size,) or not np.isfinite(scores).all():raise ValueError('Finite decision margin per directed pair required')
        margin[start:end]=scores.reshape(end-start,size)
    return ((margin-margin.T)/2.).mean(axis=1)


def rank(context,pool,head):
    rows=design(context,pool)
    if not rows:return dict(chosen=None,order=[],independence_verified=False)
    scores=strengths([v for _,v in rows],head);order=np.argsort(-scores,kind='stable')
    return dict(chosen=rows[int(order[0])][0],order=[dict(span=rows[int(i)][0],mean_symmetric_margin=float(scores[i])) for i in order],independence_verified=False,score_scope='Mean antisymmetric decision margins, not probabilities')
