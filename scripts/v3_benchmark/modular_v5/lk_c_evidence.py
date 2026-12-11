"""Independent C evidence on the existing partial15 LK fact schema.

No other grade enters the classifier. Below the fixed confidence policy it
proves no C, rather than assigning A/B/S. Missing parent is not negative truth.
"""
import numpy as np
from .contracts import ModuleResult
from .lk_partial import partial,FEATURES

THRESHOLD=.65


def evaluate(observation,model):
    if observation is None:return dict(status='missing_evidence',probability_C=None,confirmed_C=False)
    if tuple(observation['facts'])!=FEATURES:raise ValueError('Expected named partial15 LK schema, not another15-column head')
    classes=np.asarray(model.classes_)
    if classes.dtype.kind!='b' or set(classes.tolist())!={False,True}:raise ValueError('Boolean C-versus-nonC model required')
    p=float(model.predict_proba([list(observation['facts'].values())])[0,list(classes).index(True)])
    return dict(status='measured',probability_C=p,confirmed_C=p>=THRESHOLD,confidence_policy=THRESHOLD)


def assess(context,model):
    observation=partial(context);result=evaluate(observation,model);confirmed=result['confirmed_C']
    facts={**result,'observation':observation,'scope':'C evidence only; local minimum and pullbacks are hypotheses, not certified shoulders'}
    return ModuleResult('lk',context.key,'LK_partial15_C_evidence_v1','graded' if confirmed else result['status'],facts,
                        {'parent':context.parent},'C' if confirmed else None).validate(context)


def should_veto(grades,evidence):
    return grades['lk'] in ('A','B') and evidence['confirmed_C']
