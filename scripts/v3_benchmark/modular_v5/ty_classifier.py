"""Version-isolated TY classifier adapters with explicit feature boundaries.

prior11 excludes DN columns9/10/12. The inherited candidate and launch
detector remains unchanged and is not certified causally independent.
"""
from dataclasses import replace
import numpy as np
from .contracts import ModuleResult
from .ty import KEEP,NAMES
from .clock_cohort_coverage import clock_layers
from .research_runtime_v12 import predict as original_predict
from .dl_same_band_bridge import candidate_scope as bridge_scope
from .dl_preserved_veto import install as install_DL
from .dl_feature_scope_benchmark import point as original_point
from v5_terminal_span import measure

FULL_NAMES=(*NAMES[:9],'launch_body_advance','confirmation_body_advance',NAMES[9],'confirmation_upper_wick',NAMES[10])

class TYHead:
    def __init__(self,model,policy):
        if policy not in ('legacy14','prior11'):raise ValueError('Named TY column policy required')
        self.model,self.policy=model,policy;self.columns=tuple(range(14)) if policy=='legacy14' else KEEP
        if model.n_features_in_!=len(self.columns):raise ValueError('TY model schema mismatch')
    @property
    def classes_(self):return self.model.classes_
    def predict(self,X):
        X=np.asarray(X,dtype=float)
        if X.ndim!=2 or X.shape[1]!=14:raise ValueError('Frozen14-column TY observation required')
        Z=X[:,self.columns]
        if not np.isfinite(Z).all():raise ValueError('Used TY facts must be finite')
        return self.model.predict(Z)
    def grade_facts(self,facts):
        keys=FULL_NAMES if self.policy=='legacy14' else NAMES
        if set(facts)!=set(keys):raise ValueError('Unexpected named TY facts')
        return str(self.model.predict([[facts[k] for k in keys]])[0])

def assess(context,head):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected TY/launch bounds are forbidden')
    observed=measure(context.dataset['bars'],context.side);names=FULL_NAMES if head.policy=='legacy14' else NAMES;values=np.asarray(observed['facts'])[list(head.columns)];facts=dict(observation={k:v for k,v in observed.items() if k!='facts'},named_facts=dict(zip(names,values.tolist())),policy=head.policy,scope='Standalone raw TY evidence only; assembly must apply actual prerequisites. Candidate and launch hypotheses remain inherited, not reference supplied.');grade=str(head.predict([observed['facts']])[0])
    return ModuleResult('ty',context.key,'ty_fixed_observation_classifier_v1','graded',facts,dict(candidate=observed['span'],launch=[observed['launch'],observed['launch']]),grade).validate(context)

def install(bundle,head):
    b11,b10,b9,b8,b7,b5,b4=clock_layers(bundle);base={**b4.original[0],'ty':head};n4=replace(b4,original=(base,*b4.original[1:]));n5=replace(b5,previous=n4);n7=replace(b7,previous=n5);n8=replace(b8,previous=n7);n9=replace(b9,previous=n8);n10=replace(b10,previous=n9)
    return replace(bundle,previous=replace(b11,previous=n10))

def point(dataset,at,side,bundle,head):
    changed=install(bundle,head);b11,b10,*_=clock_layers(changed);selector=clock_layers(changed)[-1].pt['selector']
    with bridge_scope(selector,'close_bridge'):r,f=original_point(dataset,at,side,install_DL(b10,b11.DL_model,'no_both'))
    return r,f

def predict(snapshot,bundle,head):return original_predict(snapshot,install(bundle,head))
