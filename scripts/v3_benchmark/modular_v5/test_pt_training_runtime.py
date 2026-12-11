import unittest
import numpy as np
from .pt_training_runtime import FixedPTProbability

class PTTrainingRuntimeTest(unittest.TestCase):
    def test_synthetic_branch_has_fixed_named_classes_and66_schema(self):
        for value in [0.,1.]:
            h=FixedPTProbability(value);np.testing.assert_array_equal(h.classes_,['A','B']);np.testing.assert_array_equal(h.predict_proba(np.zeros((2,66))),[[1-value,value]]*2)
    def test_only_named_endpoints_and_full_schema(self):
        with self.assertRaises(ValueError):FixedPTProbability(.5)
        with self.assertRaises(ValueError):FixedPTProbability(0.).predict_proba([[0]*61])

if __name__=='__main__':unittest.main()
