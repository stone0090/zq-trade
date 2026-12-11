"""Within-chart preference from the unchanged17 clock facts.

Differences retain native missing values. Each original training case keeps
its total weight; inference has no reference clock, case ID or grade input.
Scores are mean antisymmetric preferences, not calibrated event chances.
"""
import numpy as np


def checked(values):
    X=np.asarray(values,dtype=float)
    if X.ndim!=2 or X.shape[1]!=17 or not len(X) or not np.isfinite(X[:,:16]).all() or np.isinf(X).any():raise ValueError('Nonempty17 clock facts with native missing final column required')
    return X


def training_pairs(cases):
    differences=[];weights=[];ids=[]
    for case in cases:
        X=checked(case['X']);y=np.asarray(case['y']);w=np.asarray(case['weights'],dtype=float)
        if y.dtype.kind!='b' or y.shape!=(len(X),) or y.sum()!=1 or w.shape!=y.shape or not np.isfinite(w).all() or np.any(w<=0):raise ValueError('One original positive and positive original case weights required')
        pos=X[y][0];negative=X[~y]
        if not len(negative):raise ValueError('At least one original negative required')
        mass=float(w.sum());pair_weight=mass/(2*len(negative))
        if not np.allclose([w[y].sum(),w[~y].sum()],[mass/2,mass/2],rtol=1e-12,atol=1e-12):raise ValueError('Original per-case class mass must already balance')
        for row in negative:differences.append(pos-row);weights.append(pair_weight);ids.append(case['n'])
    if not differences:raise ValueError('Nonempty original case cohort required')
    X=np.asarray(differences);return np.r_[X,-X],np.r_[np.ones(len(X),dtype=bool),np.zeros(len(X),dtype=bool)],np.asarray([*weights,*weights]),[*ids,*ids]


class PairwiseClockHead:
    n_features_in_=17
    classes_=np.asarray([False,True])
    def __init__(self,model):
        if model.n_features_in_!=17 or not np.array_equal(model.classes_,self.classes_):raise ValueError('Named17 Boolean preference model required')
        self.model=model

    def matrix(self,values):
        X=checked(values);n=len(X);differences=(X[:,None,:]-X[None,:,:]).reshape(n*n,17);raw=np.asarray(self.model.predict_proba(differences),dtype=float)
        if raw.shape!=(n*n,2) or not np.isfinite(raw).all() or np.any((raw<0)|(raw>1)) or not np.allclose(raw.sum(axis=1),1):raise ValueError('Valid two-class pair preferences required')
        P=raw[:,1].reshape(n,n);return .5*(P+1-P.T)

    def predict_proba(self,values):
        Q=self.matrix(values);n=len(Q);scores=(Q.sum(axis=1)-.5)/(n-1) if n>1 else np.asarray([.5]);return np.column_stack((1-scores,scores))
