"""Replace only PT's61-column head; preserve complete recipe14 and policies."""
from dataclasses import replace
import numpy as np
from .pt_grade import PTPriorHead
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import predict as previous_predict
from .ty_classifier import TYHead,point as previous_point
from .research_runtime_v3 import context_scope
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .pt_retained_body import candidate_scope as body_scope
from .pt_witness_binding import candidate_scope as binding_scope
from . import entry_assessment

class FixedPTProbability:
    """Diagnostic policy branch only; never a fitted or reported probability."""
    classes_=np.asarray(['A','B'])
    def __init__(self,value):
        if value not in (0.,1.):raise ValueError('Only synthetic A/B branch endpoints')
        self.value=value
    def predict_proba(self,X):
        X=np.asarray(X)
        if X.ndim!=2 or X.shape[1]!=66:raise ValueError('PT compatibility66 required')
        return np.tile([1-self.value,self.value],(len(X),1))

def install(bundle,model):
    if model.n_features_in_!=61 or set(model.classes_)!={'A','B'}:raise ValueError('Expected PT61 A/B model')
    b13=bundle.previous;b12=b13.previous;b11,b10,b9,b8,b7,b5,b4=clock_layers(b12);n4=replace(b4,pt={**b4.pt,'grader':PTPriorHead(model)});n5=replace(b5,previous=n4);n7=replace(b7,previous=n5);n8=replace(b8,previous=n7);n9=replace(b9,previous=n8);n10=replace(b10,previous=n9);n12=replace(b12,previous=replace(b11,previous=n10))
    return replace(bundle,previous=replace(b13,previous=n12))

def policy_branch(context,bundle,machine_point,choice):
    """PT-only guard facts, not a fabricated downstream full assessment.

When the previous actual PT downgrade stopped SF, its stored stop receipt
proves release eligibility at that earlier policy step. Only that boolean
predicate is restored for this guard diagnostic. No SF stage is claimed.
"""
    b4=clock_layers(bundle.previous.previous)[-1];raw=machine_point['raw_heads']['pt'];old=machine_point['pt_review']
    if context.side!='long' or machine_point['grades']['pt'] not in ('A','B') or raw not in ('A','B'):raise ValueError('Actual eligible machine PT A/B branch required')
    g={**machine_point['grades'],'pt':raw};restored='gap' in old and g['sf'] not in ('1st','2nd')
    if restored:g['sf']='1st' # Only membership in the eligible set is used by PT policy.
    head={**b4.pt,'grader':FixedPTProbability(0. if choice=='A' else 1.)}
    if choice not in ('A','B'):raise ValueError('Named policy branch required')
    with context_scope(b4),numeric_scope(),body_scope(),binding_scope('reaction'):
        result,trace=entry_assessment.review(context.dataset,context.at,context.side,g,head,b4.stop,enabled=True,band_mode='candidate',close_tolerance=0)
    return dict(final_PT=result['pt'],trace=trace,synthetic_probability_endpoint=choice,restored_prior_release_eligibility_predicate=restored,scope='Only final_PT and actual witness/stop guard trace, not reconstructed full grades')

def point(dataset,at,side,bundle,model):
    changed=install(bundle,model)
    return previous_point(dataset,at,side,changed.previous.previous,TYHead(changed.TY_model,'prior11'))

def predict(snapshot,bundle,model):return previous_predict(snapshot,install(bundle,model))
