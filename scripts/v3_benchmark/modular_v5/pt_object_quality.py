"""Remove only alternative-count and runner-up margin from PT quality input.

The remaining59 inherited measurements are not certified independent semantic
PT facts. This adapter guarantees invariance to the two removed meta fields,
not to changes in the selected price object or its physical measurements.
"""
import numpy as np
from .pt_grade import KEEP as PRIOR_KEEP
from . import pt_training_runtime as previous

DROP_METADATA=(43,44)
KEEP=tuple(i for i in PRIOR_KEEP if i not in DROP_METADATA)
FROM61_KEEP=tuple(j for j,i in enumerate(PRIOR_KEEP) if i not in DROP_METADATA)

def validate(model):
    if model.n_features_in_!=59 or np.asarray(model.classes_).dtype.kind not in 'USO' or set(model.classes_)!={'A','B'}:raise ValueError('PT59 A/B letter model required')

def select(X,width,columns):
    values=np.asarray(X,dtype=float)
    if values.ndim!=2 or values.shape[1]!=width:raise ValueError('Explicit PT compatibility schema required')
    result=values[:,columns]
    if not np.isfinite(result).all():raise ValueError('Observed PT facts must be finite; no imputation')
    return result

class PTObjectQualityHead:
    def __init__(self,model):validate(model);self.model=model
    @property
    def classes_(self):return self.model.classes_
    def transform(self,X):return select(X,66,KEEP)
    def predict(self,X):return self.model.predict(self.transform(X))
    def predict_proba(self,X):return self.model.predict_proba(self.transform(X))

class FromPrior61:
    """Actual61-column compatibility input, delegated to a59-column model."""
    n_features_in_=61
    def __init__(self,model):validate(model);self.model=model
    @property
    def classes_(self):return self.model.classes_
    def predict(self,X):return self.model.predict(select(X,61,FROM61_KEEP))
    def predict_proba(self,X):return self.model.predict_proba(select(X,61,FROM61_KEEP))

def install(bundle,model):return previous.install(bundle,FromPrior61(model))
def point(dataset,at,side,bundle,model):return previous.point(dataset,at,side,bundle,FromPrior61(model))
def predict(snapshot,bundle,model):return previous.predict(snapshot,bundle,FromPrior61(model))
