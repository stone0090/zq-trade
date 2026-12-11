import unittest
from unittest.mock import Mock
import numpy as np
from .ty_window_rank import WindowRanker,select,candidate_scope
from .ty_candidates import frame,observation
from . import test_ty_candidates as fixtures
import v5_joint_replay as joint

class TYWindowRankTest(unittest.TestCase):
    def test_grade_model_cannot_be_coordinate_ranker(self):
        m=Mock();m.n_features_in_=11;m.classes_=np.array(['A','B'])
        with self.assertRaises(ValueError):WindowRanker(m)
    def test_ranker_sees_only_eleven_prior_columns(self):
        f=frame(fixtures.TYCandidatesTest().data()['bars'],'long');m=Mock();m.n_features_in_=11;m.classes_=np.array([False,True]);m.decision_function.return_value=np.arange(12);r=WindowRanker(m);o,trace=select(f,r);self.assertEqual(o,observation(f,11));self.assertEqual(np.asarray(m.decision_function.call_args.args[0]).shape,(12,11));self.assertEqual(trace['role'],'coordinate_candidate_only_not_maturity_or_grade')
    def test_legacy_adapter_and_scope_restore(self):
        bars=fixtures.TYCandidatesTest().data()['bars'];before=joint.measure;receipts=[]
        with self.assertRaises(RuntimeError):
            with candidate_scope(None,receipts):self.assertEqual(joint.measure(bars,'long'),before(bars,'long'));raise RuntimeError('sentinel')
        self.assertIs(joint.measure,before);self.assertEqual(len(receipts),1)

if __name__=='__main__':unittest.main()
