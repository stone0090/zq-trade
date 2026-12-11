import unittest
import numpy as np
from .clock_gate import design,choose


class Head:
    classes_=[False,True]
    def __init__(self,p):self.p=np.asarray(p)
    def predict_proba(self,X):return np.column_stack((1-self.p,self.p))


class GateTest(unittest.TestCase):
    def data(self):
        return [(100,'long'),(102,'short')],dict(old=np.asarray([[0.]*16,[1.]*16]),retrieval=np.asarray([[0.]*43,[1.]*43]))
    def test_no_fitted_gate_keeps_original(self):
        c,v=self.data();i,t=choose(c,v,Head([.8,.2]),Head([.1,.9]),None,.5)
        self.assertEqual(i,0);self.assertEqual(t['retrieval'],1)
    def test_only_available_choices_and_no_case_identity(self):
        c,v=self.data();a,b,x=design(c,v,Head([.8,.2]),Head([.1,.9]))
        self.assertEqual((a,b),(0,1));self.assertEqual(x.shape,(22,));self.assertTrue(np.isfinite(x).all())
        i,_=choose(c,v,Head([.8,.2]),Head([.1,.9]),Head([.8]),.75)
        self.assertEqual(i,1)
