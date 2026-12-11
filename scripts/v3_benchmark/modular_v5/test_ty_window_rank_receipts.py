import unittest
from unittest.mock import patch
from . import ty_window_rank as r,test_ty_candidates as fixtures
import v5_joint_replay as joint

class TYWindowReceiptTest(unittest.TestCase):
    def test_public_duplicate_observations_require_identical_physical_context(self):
        bars=fixtures.TYCandidatesTest().data()['bars']
        def evaluate(snapshot,bundle):joint.measure(bars,'long');joint.measure(bars,'long');return dict(bar=99)
        with patch.object(r,'previous_predict',side_effect=evaluate):result=r.predict({},object(),None)
        self.assertEqual(result['TY_window_rank_observation_calls'],2)
    def test_different_contexts_are_not_silently_collapsed(self):
        bars=fixtures.TYCandidatesTest().data()['bars']
        def evaluate(snapshot,bundle):joint.measure(bars,'long');joint.measure(bars[:-1],'long');return dict(bar=99)
        with patch.object(r,'previous_predict',side_effect=evaluate):
            with self.assertRaises(AssertionError):r.predict({},object(),None)

if __name__=='__main__':unittest.main()
