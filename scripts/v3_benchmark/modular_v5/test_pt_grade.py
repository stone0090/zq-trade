import unittest
import numpy as np
from .pt_grade import PTPriorHead,DROP


class RecordingHead:
    classes_=np.asarray(['A','B'])
    def __init__(self):self.seen=[]
    def predict_proba(self,X):
        self.seen.append(np.asarray(X).copy())
        return np.tile([.8,.2],(len(X),1))
    def predict(self,X):return np.asarray(['A']*len(X))


class PTGradeIsolationTest(unittest.TestCase):
    def test_direct_confirmation_fields_never_reach_grade_estimator(self):
        model=RecordingHead();head=PTPriorHead(model)
        a=np.arange(66,dtype=float)[None,:];b=a.copy();b[:,DROP]=[-100,200,-300,400,-500]
        np.testing.assert_array_equal(head.predict_proba(a),head.predict_proba(b))
        np.testing.assert_array_equal(model.seen[0],model.seen[1])
        self.assertEqual(model.seen[0].shape,(1,61))

    def test_schema_drift_fails_instead_of_shifting_removed_columns(self):
        head=PTPriorHead(RecordingHead())
        for size in (65,67):
            with self.assertRaises(ValueError):head.predict_proba(np.ones((1,size)))


if __name__=='__main__':unittest.main()
