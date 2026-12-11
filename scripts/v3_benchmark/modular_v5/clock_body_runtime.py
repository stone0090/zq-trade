"""Market-bound derived18 input; original17 applicability gate remains fixed."""
from dataclasses import replace
import numpy as np
from .contracts import digest,MARKET_KEYS
from .clock_body_sum import append
from .clock_cohort_coverage import install_clocks
from .research_runtime_v14 import predict as original_predict

VERSION='modular-clock-last3-signed-body18-trial'


class BoundBodyHead:
    public_input_columns=17
    derived_model_columns=18
    def __init__(self,model,old17,values):
        if model.n_features_in_!=18 or not np.array_equal(model.classes_,[False,True]):raise ValueError('Derived18 Boolean pointwise head required')
        self.model=model;self.old17=np.asarray(old17,dtype=float).copy();self.values=np.asarray(values,dtype=float).copy();append(self.old17,self.values)

    def predict_proba(self,X):
        if not np.array_equal(np.asarray(X),self.old17,equal_nan=True):raise ValueError('Body fact rows belong to a different exact original17 matrix')
        return self.model.predict_proba(append(X,self.values))


def install(bundle,head):
    if head is None:return bundle
    if not isinstance(head,BoundBodyHead):raise ValueError('Explicit market-bound body adapter required')
    b13=bundle.previous;b12=install_clocks(b13.previous,head17=head)
    return replace(bundle,previous=replace(b13,previous=b12))


def predict(snapshot,bundle,model,coords,old17,facts):
    if set(snapshot)!={'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS:raise ValueError('Frozen market only')
    if digest(snapshot['dataset'])!=snapshot['sha256'] or facts['market_sha']!=snapshot['sha256'] or facts['coords']!=coords:raise ValueError('Body facts market/pool identity mismatch')
    values=[r['facts']['value'] for r in facts['observations']]
    if [(r['at'],r['side']) for r in facts['observations']]!=[tuple(c[:2]) for c in coords]:raise ValueError('Body facts coordinate order mismatch')
    r=original_predict(snapshot,install(bundle,BoundBodyHead(model,old17,values)))
    return {**r,'source_research_variant':r.get('research_variant'),'research_variant':VERSION,'clock_body_scope':'Raw17 plus one finite last3 signed net body fact. Original measured-price applicability gate (column16), old16 fallback and every grading head unchanged. Rolling3 is not an inferred first launch or DN grade.'}
