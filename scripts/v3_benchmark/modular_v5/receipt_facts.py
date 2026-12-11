"""Restore unchanged module details after a downstream-only experiment.

Final-result reuse does not automatically carry every earlier module's facts.
Missing serialization fields are distinct from explicit missing observations.
This utility never changes a model, a grade, a clock or an existing fact.
"""
from copy import deepcopy

def restore_fixed_details(current,frozen):
    if (current['input_sha'],current['at'],current['side'],current['parent'],current['rear'])!=(frozen['input_sha'],frozen['at'],frozen['side'],frozen['parent'],frozen['rear']):raise ValueError('Unchanged market context and parent required')
    if any(current['grades'][d]!=frozen['grades'][d] for d in ('dl','pt','lk','sf')) or current['pt_review']!=frozen['pt_review']:raise ValueError('Earlier module results differ')
    keys=[k for k in frozen if k.startswith(('lk_','PT_object','DL_')) or k=='measurement_roles'];result=deepcopy(current);added=[]
    for key in keys:
        if key in current:
            if current[key]!=frozen[key]:raise ValueError('Existing module detail differs: '+key)
        else:result[key]=deepcopy(frozen[key]);added.append(key)
    return result,added
