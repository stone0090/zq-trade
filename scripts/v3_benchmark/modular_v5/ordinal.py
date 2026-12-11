"""Ordered grade thresholds with explicit unsupported-threshold behavior."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

LEVELS=('C','B','A','S')


def coherent(probabilities):
    p=np.asarray(probabilities,dtype=float)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all():raise ValueError('Expected three finite cumulative probabilities')
    return np.minimum.accumulate(np.clip(p,0,1),axis=1)


class OrdinalHead:
    def __init__(self,C=.1):self.C=C
    def fit(self,X,y):
        labels=np.asarray([LEVELS.index(v) for v in y]);self.heads=[];self.classes_=np.asarray(LEVELS)
        self.n_features_in_=np.asarray(X).shape[1]
        for threshold in (1,2,3):
            target=labels>=threshold
            if len(set(target))==1:self.heads.append(float(target[0]));continue
            model=make_pipeline(StandardScaler(),LogisticRegression(C=self.C,max_iter=600))
            self.heads.append(model.fit(X,target))
        return self
    def cumulative(self,X):
        X=np.asarray(X)
        if X.ndim!=2 or X.shape[1]!=self.n_features_in_:raise ValueError('Feature schema mismatch')
        p=np.column_stack([np.full(len(X),head) if isinstance(head,float) else head.predict_proba(X)[:,1] for head in self.heads])
        return coherent(p)
    def predict(self,X):
        return np.asarray(LEVELS)[np.sum(self.cumulative(X)>=.5,axis=1)]
    def predict_proba(self,X):
        p=self.cumulative(X)
        return np.column_stack((1-p[:,0],p[:,0]-p[:,1],p[:,1]-p[:,2],p[:,2]))
