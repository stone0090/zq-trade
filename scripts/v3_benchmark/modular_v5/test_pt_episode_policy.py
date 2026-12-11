import unittest
from unittest.mock import patch
from . import pt_retained_witness as witness
from .pt_episode_trial import review


class EpisodePolicyBranchTest(unittest.TestCase):
    def test_positive_proposal_changes_only_pt_and_preserves_unobserved_downstream(self):
        grades=dict(dl='S',pt='B',lk='A',sf='不适用',ty='不适用',dn='不适用')
        proof=dict(fixture='three separate retained episodes')
        with patch.object(witness,'review',return_value=(dict(grades),dict(old='B',new='B'))),patch.object(witness,'evidence',return_value=proof):
            updated,trace=review({},30,'long',grades,{}, {},True)
        self.assertEqual(updated,{**grades,'pt':'A'})
        self.assertEqual(trace['independent_episode_proposal'],proof)
        self.assertEqual(grades['pt'],'B')
    def test_grouping_only_does_not_promote_original_b(self):
        grades=dict(dl='S',pt='B',lk='A',sf='1st',ty='C',dn='不适用')
        with patch.object(witness,'review',return_value=(dict(grades),dict(old='B',new='B'))),patch.object(witness,'evidence') as proof:
            updated,_=review({},30,'long',grades,{}, {},False)
        proof.assert_not_called();self.assertEqual(updated,grades)
