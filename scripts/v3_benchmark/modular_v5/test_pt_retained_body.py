import unittest
from .contracts import Context
from .test_pt_reaction_candidates import market
from . import pt_retained_body as m,pt_retained_witness


class TestPTRetainedBody(unittest.TestCase):
    def setUp(self):
        self.ds=market();self.proof=dict(parent=[0,13],launch=14,band=[11,12],events=[dict(peak=i,accepted=True) for i in [2,6,10]])

    def test_three_old_body_retained_events_survive(self):
        r=m.measure(Context.freeze(self.ds,14,'long'),self.proof)
        self.assertTrue(r.facts['qualifies_for_old_protection']);self.assertEqual(r.facts['qualified_pivots'],[2,6,10])

    def test_gap_open_beyond_edge_is_separate_from_retained_close(self):
        self.ds['bars'][2].update(Open=13,Close=10)
        r=m.measure(Context.freeze(self.ds,14,'long'),self.proof)
        self.assertFalse(r.facts['qualifies_for_old_protection']);self.assertEqual(r.facts['qualified_pivots'],[6,10]);self.assertNotIn('grade',r.facts)

    def test_unknown_proof_and_future_event(self):
        c=Context.freeze(self.ds,14,'long');self.assertEqual(m.measure(c,None).status,'missing_evidence')
        with self.assertRaises(ValueError):m.measure(c,{**self.proof,'events':[dict(peak=14,accepted=True)]})

    def test_assessment_scope_restores_after_error(self):
        old=pt_retained_witness.assess
        with self.assertRaises(RuntimeError):
            with m.candidate_scope():raise RuntimeError('sentinel')
        self.assertIs(pt_retained_witness.assess,old)
