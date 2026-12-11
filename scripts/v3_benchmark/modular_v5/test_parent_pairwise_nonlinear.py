import unittest
import numpy as np
from unittest.mock import patch
from .parent_pairwise_nonlinear import strengths,rank


class LinearPreference:
    n_features_in_=2
    classes_=np.array([False,True])
    def predict_proba(self,X):
        p=1/(1+np.exp(-np.asarray(X)@np.array([.3,-.2])))
        return np.column_stack((1-p,p))


class BiasedPreference(LinearPreference):
    def predict_proba(self,X):return np.tile([.1,.9],(len(X),1))


class PairwiseNonlinearTest(unittest.TestCase):
    def test_linear_control_preserves_utility_order(self):
        values=np.array([[0.,0.],[2.,1.],[-1.,3.],[1.,-1.]])
        expected=np.argsort(-(values@np.array([.3,-.2])),kind='stable')
        actual=np.argsort(-strengths(values,LinearPreference()),kind='stable')
        np.testing.assert_array_equal(actual,expected)

    def test_constant_class_bias_does_not_create_candidate_preference(self):
        np.testing.assert_array_equal(strengths([[1.,2.],[3.,4.]],BiasedPreference()),[.5,.5])

    def test_one_candidate_neutral_and_bad_schema_rejected(self):
        self.assertEqual(strengths([[1.,2.]],LinearPreference()).tolist(),[.5])
        for bad in ([],[[1.]],[[float('nan'),2.]]):
            with self.assertRaises(ValueError):strengths(bad,LinearPreference())

    def test_rank_preserves_pool_tie_order_and_has_no_grade(self):
        rows=[([10,29],np.array([1.,2.])),([2,29],np.array([1.,2.]))]
        with patch('scripts.v3_benchmark.modular_v5.parent_pairwise_nonlinear.design',return_value=rows):
            result=rank(object(),object(),LinearPreference())
        self.assertEqual(result['chosen'],[10,29])
        self.assertFalse(result['independence_verified'])
        self.assertNotIn('grade',result)


if __name__=='__main__':unittest.main()
