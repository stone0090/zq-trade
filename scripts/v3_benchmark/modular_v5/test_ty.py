import unittest
import numpy as np
from .ty import PriorOnlyTYHead,NAMES


class RecordingHead:
    def __init__(self):self.seen=[]
    def predict(self,X):
        self.seen.append(np.asarray(X).copy())
        return np.asarray(['A']*len(X))


class TYIsolationTest(unittest.TestCase):
    def test_dn_columns_cannot_reach_ty_classifier(self):
        model=RecordingHead();head=PriorOnlyTYHead(model)
        a=np.arange(14,dtype=float)[None,:];b=a.copy();b[:,[9,10,12]]=[999.,-999.,777.]
        self.assertEqual(head.predict(a).tolist(),head.predict(b).tolist())
        np.testing.assert_array_equal(model.seen[0],model.seen[1])
        self.assertEqual(model.seen[0].shape,(1,11))

    def test_named_fact_interface_rejects_downstream_inputs(self):
        head=PriorOnlyTYHead(RecordingHead());facts=dict.fromkeys(NAMES,1.)
        self.assertEqual(head.grade_facts(facts),'A')
        with self.assertRaises(ValueError):head.grade_facts({**facts,'dn_strength':10.})


if __name__=='__main__':unittest.main()
