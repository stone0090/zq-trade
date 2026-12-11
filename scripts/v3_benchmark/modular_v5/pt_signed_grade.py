"""Independent A/B evidence on the named frozen PT66 interface."""
import numpy as np
from .contracts import ModuleResult


def assess(context,producer,selector,head,parent_mode='current',pool_mode='expanded'):
    observed=producer.produce(context,selector,parent_mode,pool_mode)
    if observed.status!='measured':return observed
    if set(head.classes_)!={'A','B'}:raise ValueError('Expected frozen PT A/B head')
    p=head.predict_proba([observed.facts['vector']])[0];grade=str(head.classes_[int(np.argmax(p))])
    return ModuleResult('pt',context.key,'pt_signed_AB_evidence_v1','graded',
                        dict(observation=observed.facts,probabilities=dict(zip(map(str,head.classes_),map(float,p))),
                             supported_classes=['A','B'],scope='Independent A/B evidence; C/S eligibility and dependency assembly are external'),
                        observed.spans,grade).validate(context)
