import unittest
from unittest.mock import patch
from . import parent_evidence_runtime as original
from .parent_evidence_domain import admissible_choice,DomainParents


class ExistingDomainTests(unittest.TestCase):
    def test_nine_rejected_ten_unchanged_and_rear_guard_retained(self):
        accepted=dict(main=[10,99],rear=None)
        self.assertEqual(admissible_choice(accepted,[91,99]),(accepted,'outside_existing_core_parent_input_domain'))
        self.assertEqual(admissible_choice(accepted,[90,99]),original.guarded_choice(accepted,[90,99]))
        rear={**accepted,'rear':[80,99]};self.assertEqual(admissible_choice(rear,[90,99]),(rear,'original_rear_not_contained'))
        self.assertEqual(admissible_choice(accepted,[90.,99])[0],accepted)

    def test_local_binding_restored_on_failure(self):
        saved=original.guarded_choice;s=DomainParents(object())
        with patch.object(original.EvidenceParents,'select',side_effect=RuntimeError('sentinel')):
            with self.assertRaisesRegex(RuntimeError,'sentinel'):s.select({},'long')
        self.assertIs(original.guarded_choice,saved)


if __name__=='__main__':unittest.main()
