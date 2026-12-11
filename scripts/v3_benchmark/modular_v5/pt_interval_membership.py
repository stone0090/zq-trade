"""Binary interval-membership loss with the original forest geometry/weights.

Price intervals enter training/scoring only. The runtime adapter accepts solely
the original candidate feature matrix and returns an ordinary lower-is-better
selection cost. This does not certify the selected price object's semantics.
"""
import numpy as np
from sklearn.ensemble import RandomForestClassifier


def fit(original, X, inside, weights):
    params=original.get_params().copy()
    if params.pop('criterion')!='squared_error':raise ValueError('Pinned original squared-error forest required')
    model=RandomForestClassifier(**params,criterion='gini',class_weight=None)
    model.fit(X,inside,sample_weight=weights)
    if not np.array_equal(model.classes_,[False,True]):raise ValueError('Both membership classes required')
    return model


class ProbabilityCost:
    def __init__(self,model):
        if not np.array_equal(model.classes_,[False,True]):raise ValueError('Boolean interval-membership model required')
        self.model=model
    @property
    def n_features_in_(self):return self.model.n_features_in_
    def predict(self,X):
        values=np.asarray(X,dtype=float)
        if values.ndim!=2 or values.shape[1]!=self.n_features_in_ or not np.isfinite(values).all():raise ValueError('Finite original candidate matrix required')
        probabilities=np.asarray(self.model.predict_proba(values))
        if probabilities.shape!=(len(values),2) or not np.isfinite(probabilities).all():raise ValueError('Finite membership probabilities required')
        return -probabilities[:,1]
