"""PT compatibility bridge excluding five direct confirmation-candle fields."""
import numpy as np

DROP=(36,46,47,48,49)
KEEP=tuple(i for i in range(66) if i not in DROP)


class PTPriorHead:
    def __init__(self,model):self.model=model
    @property
    def classes_(self):return self.model.classes_
    def transform(self,X):
        values=np.asarray(X)
        if values.ndim!=2 or values.shape[1]!=66:raise ValueError('Expected frozen 66-field PT schema')
        return values[:,KEEP]
    def predict(self,X):return self.model.predict(self.transform(X))
    def predict_proba(self,X):return self.model.predict_proba(self.transform(X))
