import unittest
import numpy as np
from .dl_preserved_veto import RetainedCHead


class Head:
    def __init__(self,values,reverse=False):self.values=np.asarray(values);self.classes_=np.asarray(['S','C'] if reverse else ['C','S'])
    def predict(self,X):return self.classes_[self.predict_proba(X).argmax(axis=1)]
    def predict_proba(self,X):return np.column_stack([self.values if c=='C' else 1-self.values for c in self.classes_])


class RetainedCTest(unittest.TestCase):
    def test_existing_C_survives_and_new_C_can_veto_both_S_can_pass(self):
        old=Head([.8,.2,.8,.2]);new=Head([.2,.8,.8,.2],True);head=RetainedCHead(old,new);X=np.zeros((4,83));np.testing.assert_array_equal(head.predict(X),['C','C','C','S']);np.testing.assert_allclose(head.predict_proba(X),[[.8,.2],[.8,.2],[.8,.2],[.2,.8]])
    def test_rejects_different_targets(self):
        old=Head([.8]);new=Head([.2]);new.classes_=np.array(['A','B'])
        with self.assertRaises(ValueError):RetainedCHead(old,new)
