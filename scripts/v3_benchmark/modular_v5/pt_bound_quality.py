"""PT quality on one supplied market parent and upstream-selected price band.

Only35 price-event features enter the frozen quality head: no LK/SF/TY/DN
grades, launch/confirmation features or case metadata. The caller owns scope.
Training provenance is checked separately; supplied coordinates are not GT here.
"""
import numpy as np
from .contracts import ModuleResult
from .facts import plain
from .pt import normalize
from v5_band_diagnostic import reaction_facts
from v5_band_close_transition import observed_layers


def assess(context,band,model):
    if not band[0]<=band[1]:raise ValueError('Ordered market band required')
    if context.parent is None:
        return ModuleResult('pt',context.key,'bound35_frozen_quality_v1','missing_evidence',{'reason':'missing_parent'},{}).validate(context)
    start,end=context.parent;rows=normalize(context.dataset['bars'][start:end+1],context.side)
    if len(rows)<4:
        return ModuleResult('pt',context.key,'bound35_frozen_quality_v1','missing_evidence',{'reason':'short_price_window'},{'parent':context.parent}).validate(context)
    signed=band if context.side=='long' else [-band[1],-band[0]]
    physical=list(map(float,reaction_facts(rows,signed)));layers,trace=observed_layers(rows,signed);vector=physical+list(map(float,layers))
    if len(vector)!=35 or set(model.classes_)!={'A','B'}:raise ValueError('Expected frozen35-field A/B quality head')
    prob=model.predict_proba([vector])[0];grade=str(model.classes_[int(np.argmax(prob))])
    return ModuleResult('pt',context.key,'bound35_frozen_quality_v1','graded',dict(
        vector=vector,band=list(map(float,band)),probabilities=dict(zip(map(str,model.classes_),map(float,prob))),
        event_trace=plain(trace),scope='Only the supplied parent and price object; neither location nor quality is certified by a grade alone.'),
        {'price_quality_window':context.parent},grade).validate(context)


class BoundProbabilities:
    """Compatibility adapter verifies the legacy reviewer chose this same object."""
    def __init__(self,classes,probabilities,expected_prior35):
        self.classes_=np.asarray(classes);self.probabilities=np.asarray(probabilities);self.expected=np.asarray(expected_prior35)
    def predict_proba(self,X):
        values=np.asarray(X)
        if values.ndim!=2 or values.shape[1]!=66:raise ValueError('Expected legacy66-field reviewer input')
        np.testing.assert_allclose(values[:,:35],np.tile(self.expected,(len(values),1)),rtol=1e-12,atol=1e-12)
        return np.tile(self.probabilities,(len(values),1))
    def predict(self,X):return self.classes_[np.argmax(self.predict_proba(X),axis=1)]
