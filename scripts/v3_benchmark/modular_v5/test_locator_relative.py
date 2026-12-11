import unittest
import numpy as np
from .locator_relative import enrich


class LocatorRelativeTest(unittest.TestCase):
    def test_ranks_are_relative_to_same_chart_direction(self):
        coords=[(1,'long'),(1,'short'),(2,'long'),(2,'short')]
        X=np.tile([1.,100.,2.,200.],(16,1)).T
        result=enrich(coords,X)
        np.testing.assert_array_equal(result[:,:16],X)
        np.testing.assert_allclose(result[:,16:],np.tile([.5,.5,1.,1.],(7,1)).T)
        np.testing.assert_array_equal(enrich(coords,X*10)[:,16:],result[:,16:])

    def test_order_and_ties_do_not_change_rank_meaning(self):
        coords=[(1,'long'),(2,'long'),(3,'long')];X=np.ones((3,16))
        np.testing.assert_array_equal(enrich(coords,X)[:,16:],np.ones((3,7)))
        X[2,:]=2.;order=[2,0,1]
        np.testing.assert_array_equal(enrich([coords[i] for i in order],X[order])[:,16:],enrich(coords,X)[order,16:])

    def test_misalignment_and_unknown_direction_fail(self):
        with self.assertRaises(ValueError):enrich([(1,'long')],np.zeros((2,16)))
        with self.assertRaises(ValueError):enrich([(1,'auto')],np.zeros((1,16)))


if __name__=='__main__':unittest.main()
