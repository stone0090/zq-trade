"""Preserve which side has the existing optional price fact in a pair.

Runtime inputs remain the original17 facts. Pair representation appends only
observed(left)-observed(right); the original price delta stays native NaN.
"""
import numpy as np
from .clock_pairwise import checked,training_pairs,PairwiseClockHead


def training_pairs_with_mask(cases):
    X,y,w,ids=training_pairs(cases);flags=[]
    for case in cases:
        Z=checked(case['X']);positive=np.asarray(case['y'],dtype=bool);observed=np.isfinite(Z[:,-1]).astype(float);flags.extend(observed[positive][0]-observed[~positive])
    flags=np.asarray(flags);return np.column_stack((X,np.r_[flags,-flags])),y,w,ids


class PairwiseMaskClockHead(PairwiseClockHead):
    # The public prediction input still has17physical facts, not18.
    def __init__(self,model):
        if model.n_features_in_!=18 or not np.array_equal(model.classes_,self.classes_):raise ValueError('18column paired preference with signed availability flag required')
        self.model=model

    def matrix(self,values):
        X=checked(values);n=len(X);observed=np.isfinite(X[:,-1]).astype(float);delta=(X[:,None,:]-X[None,:,:]).reshape(n*n,17);mask=(observed[:,None]-observed[None,:]).reshape(n*n);raw=np.asarray(self.model.predict_proba(np.column_stack((delta,mask))),dtype=float)
        if raw.shape!=(n*n,2) or not np.isfinite(raw).all() or np.any((raw<0)|(raw>1)) or not np.allclose(raw.sum(axis=1),1):raise ValueError('Valid two-class preferences required')
        P=raw[:,1].reshape(n,n);return .5*(P+1-P.T)
