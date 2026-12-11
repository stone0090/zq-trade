"""Expose four different DL count candidates without calling any independent.

The three anchors are inherited balance-envelope estimates; the selected
structure is an upstream market hypothesis. None is ground-truth accumulation.
"""
from . import lk_prelaunch
from .contracts import ModuleResult
from v3_entry_benchmark import features


def measure(context):
    if context.at<97:raise ValueError('Closed prefix too short for inherited multi-window facts')
    values,starts=features(context.dataset['bars'],context.side,context.parent);end=context.at-1
    counts={'selected_structure':int(values['v3_count'])};spans={'selected_structure':context.parent}
    for length,start in zip((32,64,96),starts):
        label='balance_envelope_'+str(length);counts[label]=int(values[f'w{length}_count']);spans[label]=[int(start),end]
        assert counts[label]==end-start+1
    facts=dict(counts=counts,reaches90={k:v>=90 for k,v in counts.items()},independence='not_established',selected_structure_includes_event=context.parent is not None and context.parent[1]==context.at,
               max_count_is_shared_structure=False,scope='Counts measure different intervals and price envelopes. Their maximum does not establish accumulation at one price object; a short selected interval does not negate a distinct earlier accumulation.')
    return ModuleResult('dl',context.key,'dl_count_context_roles_v1','measured',facts,spans).validate(context)
