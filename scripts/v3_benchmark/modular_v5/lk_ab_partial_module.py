"""Standalone A/B grading on an explicitly owned LK measurement context."""
from .contracts import ModuleResult
from .lk_partial import partial
from .lk_ab_partial_runtime import evaluate


def assess(context,head,policy='partial15'):
    observation=partial(context);evidence=evaluate(observation,head,policy)
    grade=evidence['grade']
    return ModuleResult('lk',context.key,'LK_AB15_'+policy,
                        'graded' if grade is not None else ('missing_evidence' if observation is None else 'measured'),
                        dict(observation=observation,evidence=evidence,
                             scope='A/B evidence only; C qualification and downstream gates are external'),
                        dict(parent=context.parent),grade).validate(context)
