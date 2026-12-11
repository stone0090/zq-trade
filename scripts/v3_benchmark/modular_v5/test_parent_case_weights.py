import unittest
import numpy as np
from .parent_case_weights import weights


class CaseWeightsTest(unittest.TestCase):
    def test_equal_total_mass_per_case_and_mean_one(self):
        order=[1,2,2,2,3,3];w=weights(order)
        np.testing.assert_array_equal(w,[2.,2/3,2/3,2/3,1.,1.])
        for n in {1,2,3}:self.assertAlmostEqual(sum(v for k,v in zip(order,w) if k==n),2.)
        self.assertAlmostEqual(w.sum(),len(order))

    def test_symmetric_pairs_keep_equal_class_weight(self):
        order=[1,2,2,2];w=weights(order)
        both=np.r_[w,w]
        self.assertEqual(both[:4].sum(),both[4:].sum())
        self.assertEqual(both.sum(),8.)

    def test_empty_training_not_imputed(self):
        with self.assertRaises(ValueError):weights([])


if __name__=='__main__':unittest.main()
