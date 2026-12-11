import unittest
import numpy as np
from .clock_direction_feature import enrich


class ClockDirectionFeatureTest(unittest.TestCase):
    def test_only_explicit_direction_is_appended(self):
        X=np.arange(32.).reshape(2,16);coords=[(100,'long',3.,2.),(100,'short',1.,2.)];Z=enrich(coords,X)
        np.testing.assert_array_equal(Z[:,:16],X);np.testing.assert_array_equal(Z[:,-1],[1.,-1.])
        other=[(7,'long',99.,10.),(120,'short',-2.,30.)]
        np.testing.assert_array_equal(enrich(other,X),Z)
    def test_missing_direction_wrong_schema_and_nonfinite_are_rejected(self):
        for coords,X in [([(100,'unknown',3.,2.)],np.zeros((1,16))),([],np.zeros((1,16))),([(100,'long',3.,2.)],np.zeros((1,17))),([(100,'long')],np.zeros((1,16))),([(100,'long',3.,2.)],np.full((1,16),np.nan))]:
            with self.assertRaises(ValueError):enrich(coords,X)
