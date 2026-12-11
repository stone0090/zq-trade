import unittest
from unittest.mock import Mock
import numpy as np
from .ty_classifier import TYHead,FULL_NAMES,KEEP,NAMES

class TYClassifierTest(unittest.TestCase):
    def model(self,n):
        m=Mock();m.n_features_in_=n;m.classes_=np.asarray(['A','B','C']);m.predict.return_value=np.asarray(['B']);return m
    def test_exact_named_column_roles(self):self.assertEqual(tuple(FULL_NAMES[k] for k in KEEP),NAMES)
    def test_prior_model_never_receives_DN(self):
        m=self.model(11);h=TYHead(m,'prior11');X=np.arange(14,dtype=float).reshape(1,14);X[:,[9,10,12]]=np.nan;self.assertEqual(h.predict(X).tolist(),['B']);np.testing.assert_array_equal(m.predict.call_args[0][0],np.arange(14).reshape(1,14)[:,KEEP]);self.assertEqual(h.grade_facts(dict(zip(NAMES,range(11)))),'B')
    def test_policy_and_schema_are_required(self):
        with self.assertRaises(ValueError):TYHead(self.model(11),'legacy14')
        h=TYHead(self.model(11),'prior11')
        with self.assertRaises(ValueError):h.predict([[0]*11])
        with self.assertRaises(ValueError):h.grade_facts({**dict(zip(NAMES,range(11))),'launch_body_advance':1})
    def test_used_nonfinite_fact_is_not_imputed(self):
        m=self.model(14);h=TYHead(m,'legacy14');v=np.zeros((1,14));v[0,9]=np.nan
        with self.assertRaises(ValueError):h.predict(v)
        m.predict.assert_not_called()

if __name__=='__main__':unittest.main()
