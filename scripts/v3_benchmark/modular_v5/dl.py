"""DL's deterministic duration decision, separate from structural independence.

An independent parent is required for an S. Counting 90 bars cannot certify
that premise. The machine-count control below deliberately exposes the error
from assuming a legacy-selected parent is already independent and correct.
"""
from .contracts import ModuleResult


def assess(context, independent=None):
    if context.parent is None:
        return ModuleResult('dl',context.key,'dl_duration_v1','missing_evidence',{},{}).validate(context)
    count=context.parent[1]-context.parent[0]+1
    facts=dict(count=count,independent=independent,reaches_90=count>=90)
    if independent is None:
        return ModuleResult('dl',context.key,'dl_duration_v1','measured',facts,
                            {'parent':context.parent}).validate(context)
    if not isinstance(independent,bool):raise ValueError('Independence must be True, False or unknown')
    return ModuleResult('dl',context.key,'dl_duration_v1','graded',facts,
                        {'parent':context.parent},'S' if independent and count>=90 else 'C').validate(context)
