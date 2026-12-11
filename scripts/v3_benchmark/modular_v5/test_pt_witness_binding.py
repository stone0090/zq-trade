import unittest
import numpy as np
from unittest.mock import patch
from .contracts import Context
from . import pt_witness_binding as m,entry_assessment,retained_trial_runtime
from .test_pt_reaction_candidates import market


class TestPTWitnessBinding(unittest.TestCase):
    def setUp(self):
        self.c=Context.freeze(market(),14,'long');self.proof=dict(band=[11,12],parent=[0,13],launch=14,pivots=[2,6,10])

    def test_disjoint_witness_rejected_without_grade(self):
        r=m.assess(self.c,[9,10],self.proof)
        self.assertFalse(r.facts['allow_legacy_protection']);self.assertNotIn('grade',r.facts)

    def test_real_selector_numpy_band_preserves_durable_contract(self):
        r=m.assess(self.c,[np.float64(9),np.float64(10)],self.proof)
        self.assertIs(type(r.facts['overlap']),bool)

    def test_overlap_retains_old_protection(self):
        for band in ([11.5,12.5],[12,13]):self.assertTrue(m.assess(self.c,band,self.proof).facts['allow_legacy_protection'])

    def test_missing_proof_is_not_a_negative_grade(self):
        r=m.assess(self.c,[11,12],None);self.assertEqual(r.status,'missing_evidence');self.assertNotIn('allow_legacy_protection',r.facts)

    def test_future_and_invalid_bands_rejected(self):
        with self.assertRaises(ValueError):m.assess(self.c,[float('nan'),12],self.proof)
        with self.assertRaises(ValueError):m.assess(self.c,[11,12],{**self.proof,'parent':[0,14]})
        with self.assertRaises(ValueError):m.assess(self.c,[11,12],{**self.proof,'pivots':[2,6,15]})

    def test_affine_object_binding(self):
        for scale,offset in [(3,7),(.2,-40)]:
            proof={**self.proof,'band':[scale*v+offset for v in self.proof['band']]}
            for band in ([9,10],[11.5,12.5]):
                a=m.assess(self.c,band,self.proof);b=m.assess(self.c,[scale*v+offset for v in band],proof)
                self.assertEqual(a.facts['allow_legacy_protection'],b.facts['allow_legacy_protection'])

    def test_both_real_assembly_callers_restored_after_error(self):
        old_a=entry_assessment.review;old_b=retained_trial_runtime.review
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with m.candidate_scope('reaction'):raise RuntimeError('sentinel')
        self.assertIs(entry_assessment.review,old_a);self.assertIs(retained_trial_runtime.review,old_b)
