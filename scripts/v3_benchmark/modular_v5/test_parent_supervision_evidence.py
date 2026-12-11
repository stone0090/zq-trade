import unittest
from .parent_supervision_evidence import label


class ParentEvidenceLabelsTests(unittest.TestCase):
    def test_unknown_is_not_a_negative_and_no_rejection_fuzz(self):
        r=dict(start=100,end=199)
        self.assertEqual(label([100,199],r,[110])['label'],'registered_positive')
        self.assertEqual(label([150,199],r,[110])['label'],'unknown')
        self.assertEqual(label([111,199],r,[110])['label'],'unknown')
        self.assertEqual(label([110,199],r,[110])['label'],'explicit_negative')

    def test_exact_documented_rejection_has_priority_over_registration_tolerance(self):
        r=dict(start=100,end=199);a=label([99,199],r,[99])
        self.assertTrue(a['canonical_hit']);self.assertEqual(a['label'],'explicit_negative')
        self.assertEqual(label([110,197],r,[110])['label'],'unknown')
        self.assertEqual(label([110,203],r,[110])['label'],'unknown')

    def test_invalid_bounds_and_bad_evidence_rejected(self):
        r=dict(start=100,end=199)
        for span,bad in (([100,99],[]),([100.,199],[]),([100,199],[200])):
            with self.assertRaises(ValueError):label(span,r,bad)
        self.assertNotIn('grade',label([100,199],r,[]))


if __name__=='__main__':unittest.main()
