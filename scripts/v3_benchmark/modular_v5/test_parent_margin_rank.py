import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from .parent_margin_rank import strengths,rank


class ParentMarginTests(unittest.TestCase):
    def head(self):return SimpleNamespace(n_features_in_=2,classes_=np.asarray([False,True]),decision_function=lambda X:np.asarray(X)@np.asarray([.3,-.2])+7.)

    def test_linear_utility_and_batching_exact_order(self):
        X=np.asarray([[0.,0.],[2.,1.],[-1.,3.],[1.,-1.]])
        u=X@np.asarray([.3,-.2]);s=strengths(X,self.head());np.testing.assert_allclose(s,u-u.mean(),atol=1e-14,rtol=1e-14)
        np.testing.assert_array_equal(np.argsort(-s),np.argsort(-u))
        np.testing.assert_array_equal(s,strengths(X,self.head(),1))

    def test_constant_bias_cancels_singleton_and_permutation(self):
        h=self.head();h.decision_function=lambda X:np.full(len(X),100.)
        np.testing.assert_array_equal(strengths([[1,2],[3,4]],h),[0.,0.]);self.assertEqual(strengths([[1,2]],h).tolist(),[0.])
        X=np.asarray([[0.,0.],[2.,1.],[-1.,3.]])
        np.testing.assert_allclose(strengths(X[::-1],self.head()),strengths(X,self.head())[::-1],atol=1e-14)

    def test_bad_schema_and_nonfinite_rejected(self):
        for X in ([],[[1.]],[[float('nan'),1.]]):
            with self.assertRaises(ValueError):strengths(X,self.head())
        h=self.head();h.decision_function=lambda X:np.full(len(X),float('inf'))
        with self.assertRaises(ValueError):strengths([[1.,2.],[2.,3.]],h)

    def test_exact_ties_keep_pool_order_and_no_grade_claim(self):
        rows=[([10,29],np.asarray([1.,2.])),([2,29],np.asarray([1.,2.]))]
        with patch('scripts.v3_benchmark.modular_v5.parent_margin_rank.design',return_value=rows):r=rank(object(),object(),self.head())
        self.assertEqual(r['chosen'],[10,29]);self.assertFalse(r['independence_verified']);self.assertNotIn('grade',r)


if __name__=='__main__':unittest.main()
