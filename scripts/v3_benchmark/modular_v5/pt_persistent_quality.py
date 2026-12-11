"""One extra continuous spacing feature on the independent35-field PT head."""
import numpy as np
from .contracts import ModuleResult
from .facts import plain
from .pt import normalize
from .pt_time_persistence import measure as persistence
from v5_band_diagnostic import reaction_facts
from v5_band_close_transition import observed_layers


def features(context,band):
    if not band[0]<=band[1]:raise ValueError('Ordered band required')
    if context.parent is None:
        return ModuleResult('pt',context.key,'bound36_spacing_quality_v1','missing_evidence',{'reason':'missing_parent'},{}).validate(context)
    start,end=context.parent;rows=normalize(context.dataset['bars'][start:end+1],context.side)
    if len(rows)<4:
        return ModuleResult('pt',context.key,'bound36_spacing_quality_v1','missing_evidence',{'reason':'short_window'},{'parent':context.parent}).validate(context)
    signed=band if context.side=='long' else [-band[1],-band[0]]
    old=list(map(float,reaction_facts(rows,signed)));layers,trace=observed_layers(rows,signed);old+=list(map(float,layers));assert len(old)==35
    measured=persistence(rows,signed)
    return ModuleResult('pt',context.key,'bound36_spacing_quality_v1','measured',dict(vector=old+[measured['value']],
        band=list(map(float,band)),spacing=measured,event_trace=plain(trace)),{'price_quality_window':context.parent}).validate(context)


def assess(context,band,model):
    result=features(context,band)
    if result.status!='measured':return result
    if set(model.classes_)!={'A','B'}:raise ValueError('A/B component model required')
    prob=model.predict_proba([result.facts['vector']])[0];grade=str(model.classes_[int(np.argmax(prob))])
    return ModuleResult('pt',context.key,result.algorithm,'graded',
        {**result.facts,'probabilities':dict(zip(map(str,model.classes_),map(float,prob)))},result.spans,grade).validate(context)
