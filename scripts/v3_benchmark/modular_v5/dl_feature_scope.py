"""Name the DL compatibility inputs; ablate direct event and old grade columns.

Removing columns does not certify the remaining parent or a prelaunch-only
measurement: the inherited run locator and structure selector still depend on
the visible event. This isolates two input groups without changing geometry.
"""
import numpy as np
from .contracts import DIMS

EVENT=('band_cross_margin','body_advance','gap_at_start','rejection_at_end',
       'push_over_tail_4','push_over_tail_8','push_over_tail_16','push_over_tail_32',
       'w32_crossing','w64_crossing','w96_crossing')
OLD_GRADES=tuple('old_'+d+'_grade' for d in DIMS)
POLICIES=('control','no_event','no_old_grades','no_both')


def schema(features):
    names=tuple(features)+OLD_GRADES
    if len(features)!=77 or len(set(names))!=83 or not set(EVENT)<=set(features):raise ValueError('Expected frozen83-column compatibility schema')
    return names


def keep(features,policy):
    if policy not in POLICIES:raise ValueError('Frozen DL input policy required')
    names=schema(features);drop=set(EVENT if policy in ('no_event','no_both') else ())|set(OLD_GRADES if policy in ('no_old_grades','no_both') else ())
    return tuple(i for i,k in enumerate(names) if k not in drop)


class DLFeatureHead:
    def __init__(self,model,features,policy):self.model=model;self.features=tuple(features);self.policy=policy;self.indices=keep(features,policy)
    @property
    def classes_(self):return self.model.classes_
    def transform(self,X):
        values=np.asarray(X,dtype=np.float32)
        if values.ndim!=2 or values.shape[1]!=83:raise ValueError('Expected83 DL compatibility measurements')
        return values[:,self.indices]
    def predict(self,X):return self.model.predict(self.transform(X))
    def predict_proba(self,X):return self.model.predict_proba(self.transform(X))
