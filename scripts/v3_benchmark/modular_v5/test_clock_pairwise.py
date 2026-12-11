import unittest
import numpy as np
from .clock_pairwise import PairwiseClockHead,training_pairs


class BiasedPreference:
    n_features_in_=17
    classes_=np.asarray([False,True])
    def predict_proba(self,X):
        p=1/(1+np.exp(-(X[:,0]+.4+.2*np.isnan(X[:,-1]))));return np.column_stack((1-p,p))


class ClockPairwiseTests(unittest.TestCase):
    def test_pair_mass_symmetry_missing_and_original_order(self):
        X=np.zeros((3,17));X[:,0]=[1,2,3];X[0,-1]=np.nan;cases=[dict(n=8,X=X,y=[True,False,False],weights=[1.,.5,.5]),dict(n=2,X=X[:2],y=[False,True],weights=[1.,1.])];Z,y,w,ids=training_pairs(cases)
        self.assertEqual(ids,[8,8,2,8,8,2]);np.testing.assert_array_equal(Z[:3],-Z[3:]);self.assertEqual(y.tolist(),[True,True,True,False,False,False]);self.assertTrue(np.isnan(Z[0,-1]));self.assertTrue(np.isfinite(Z[:,:16]).all())
        for n in (8,2):self.assertAlmostEqual(w[np.asarray(ids)==n].sum(),2.)
        self.assertAlmostEqual(w[y].sum(),w[~y].sum())

    def test_antisymmetric_probability_and_permutation_equivariance(self):
        X=np.zeros((4,17));X[:,0]=[3,1,4,2];X[0,-1]=np.nan;head=PairwiseClockHead(BiasedPreference());Q=head.matrix(X);np.testing.assert_allclose(Q+Q.T,1);np.testing.assert_allclose(Q.diagonal(),.5);p=head.predict_proba(X);self.assertEqual(int(p[:,1].argmax()),2);np.testing.assert_allclose(p.sum(axis=1),1)
        order=[2,0,3,1];np.testing.assert_allclose(head.predict_proba(X[order]),p[order]);np.testing.assert_allclose(head.predict_proba(X[:1]),[[.5,.5]])

    def test_invalid_schema_labels_or_class_mass_rejected(self):
        X=np.zeros((2,17));head=PairwiseClockHead(BiasedPreference())
        with self.assertRaises(ValueError):head.predict_proba(X[:,:16])
        bad=X.copy();bad[0,1]=np.nan
        with self.assertRaises(ValueError):head.predict_proba(bad)
        for y,w in (([True,True],[1,1]),([True,False],[1,2]),([1,0],[1,1])):
            with self.assertRaises(ValueError):training_pairs([dict(n=1,X=X,y=y,weights=w)])


if __name__=='__main__':unittest.main()
