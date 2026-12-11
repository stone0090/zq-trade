import unittest
import numpy as np
from .clock_pairwise import training_pairs
from .clock_pairwise_mask import training_pairs_with_mask,PairwiseMaskClockHead


class AvailabilityPreference:
    n_features_in_=18
    classes_=np.asarray([False,True])
    def predict_proba(self,X):
        p=1/(1+np.exp(-2*X[:,-1]));return np.column_stack((1-p,p))


class ClockAvailabilityTests(unittest.TestCase):
    def test_only_one_orientation_flag_appended_and_original_pairs_exact(self):
        X=np.zeros((4,17));X[:,-1]=[1.,np.nan,2.,np.nan];cases=[dict(n=9,X=X,y=[True,False,False,False],weights=[1.,1/3,1/3,1/3]),dict(n=2,X=X[:2],y=[False,True],weights=[1.,1.])];a,y,w,ids=training_pairs(cases);b,t,v,newids=training_pairs_with_mask(cases);np.testing.assert_array_equal(a,b[:,:17]);np.testing.assert_array_equal(y,t);np.testing.assert_array_equal(w,v);self.assertEqual(ids,newids);self.assertEqual(b[:4,-1].tolist(),[1,0,1,-1]);np.testing.assert_array_equal(b[:4],-b[4:]);self.assertTrue(np.isnan(b[0,16]));self.assertEqual(b.shape[1],18)

    def test_left_only_right_only_and_bothmissing_distinguished(self):
        X=np.zeros((3,17));X[1:,-1]=np.nan;head=PairwiseMaskClockHead(AvailabilityPreference());Q=head.matrix(X);self.assertGreater(Q[0,1],.5);self.assertLess(Q[1,0],.5);self.assertEqual(Q[1,2],.5);np.testing.assert_allclose(Q+Q.T,1);self.assertEqual(int(head.predict_proba(X)[:,1].argmax()),0);order=[2,0,1];np.testing.assert_allclose(head.predict_proba(X[order]),head.predict_proba(X)[order]);self.assertEqual(head.n_features_in_,17)


if __name__=='__main__':unittest.main()
