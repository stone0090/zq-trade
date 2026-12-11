import unittest
from unittest.mock import Mock
import numpy as np
from .pt_object_quality import PTObjectQualityHead,FromPrior61,KEEP,FROM61_KEEP
from .pt_grade import PTPriorHead

class PTObjectQualityTest(unittest.TestCase):
    def model(self):
        m=Mock();m.n_features_in_=59;m.classes_=np.array(['A','B']);m.predict_proba.return_value=np.array([[.6,.4]]);return m
    def test_schema_removes_exact_two_meta_and_original_five_DN_columns(self):
        self.assertEqual(len(KEEP),59);self.assertEqual(set(range(66))-set(KEEP),{36,43,44,46,47,48,49})
    def test_ignored_meta_cannot_reach_model_even_as_nan(self):
        m=self.model();h=PTObjectQualityHead(m);X=np.arange(66,dtype=float).reshape(1,66);X[:,[43,44]]=np.nan;h.predict_proba(X);np.testing.assert_array_equal(m.predict_proba.call_args.args[0],np.arange(66).reshape(1,66)[:,KEEP])
    def test_old61_bridge_and_new66_bridge_have_identical_model_input(self):
        a=self.model();b=self.model();X=np.arange(66).reshape(1,66);PTObjectQualityHead(a).predict_proba(X);PTPriorHead(FromPrior61(b)).predict_proba(X);np.testing.assert_array_equal(a.predict_proba.call_args.args[0],b.predict_proba.call_args.args[0]);self.assertEqual(len(FROM61_KEEP),59)
    def test_wrong_role_shape_or_used_missing_data_rejected(self):
        m=self.model();m.classes_=np.array([False,True])
        with self.assertRaises(ValueError):PTObjectQualityHead(m)
        h=PTObjectQualityHead(self.model())
        with self.assertRaises(ValueError):h.predict_proba([[0]*59])
        X=np.zeros((1,66));X[0,0]=np.nan
        with self.assertRaises(ValueError):h.predict_proba(X)

if __name__=='__main__':unittest.main()
