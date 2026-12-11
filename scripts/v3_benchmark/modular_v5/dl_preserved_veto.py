"""Preserve an existing DL C while allowing an additional numerical veto.

This is a logical combination of two empirical heads. A predicted C is not
promoted to proven structural failure, and a joint S does not certify the
accumulation boundary. The maximum score below is not calibrated probability.
"""
from dataclasses import replace
import numpy as np
from .dl_feature_scope import DLFeatureHead
from .research_runtime_v10 import predict as original_predict


class RetainedCHead:
    def __init__(self,old,new):
        self.old,self.new=old,new
        if set(old.classes_)!={'C','S'} or set(new.classes_)!={'C','S'}:raise ValueError('Two C/S DL heads required')
    @property
    def classes_(self):return self.old.classes_
    def predict(self,X):
        old=self.old.predict(X);new=self.new.predict(X)
        return np.where(old=='C','C',new)
    def predict_proba(self,X):
        a=self.old.predict_proba(X)[:,list(self.old.classes_).index('C')];b=self.new.predict_proba(X)[:,list(self.new.classes_).index('C')];c=np.maximum(a,b)
        return np.column_stack([c if k=='C' else 1-c for k in self.classes_])


def install(bundle,model,policy):
    b9=bundle.previous;b8=b9.previous;b7=b8.previous;b5=b7.previous;b4=b5.previous;old=b4.original[0]
    head=RetainedCHead(old['grades']['dl'],DLFeatureHead(model,old['features'],policy))
    base={**old,'grades':{**old['grades'],'dl':head}};changed=replace(b4,original=(base,*b4.original[1:]))
    return replace(bundle,previous=replace(b9,previous=replace(b8,previous=replace(b7,previous=replace(b5,previous=changed)))))


def predict(snapshot,bundle,model,policy):return original_predict(snapshot,install(bundle,model,policy))
