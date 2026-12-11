"""Enforce the existing downstream explicit-structure input domain only.

Historical proposal descriptors allow9bars; the unchanged core measurement
requires10. Keep the original parent if the top hypothesis is not admissible.
Do not remove proposals, retune rankers or infer structural independence.
"""
from unittest.mock import patch
from . import parent_evidence_runtime as original

ORIGINAL_GUARD=original.guarded_choice


def admissible_choice(accepted,proposed):
    if proposed is not None and (len(proposed)!=2 or any(type(v) is not int for v in proposed) or proposed[1]-proposed[0]+1<10):return accepted,'outside_existing_core_parent_input_domain'
    return ORIGINAL_GUARD(accepted,proposed)


class DomainParents(original.EvidenceParents):
    def select(self,frozen,side):
        with patch.object(original,'guarded_choice',admissible_choice):return super().select(frozen,side)
