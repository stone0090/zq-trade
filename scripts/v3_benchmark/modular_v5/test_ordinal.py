import unittest
import numpy as np
from .ordinal import OrdinalHead,coherent


class OrdinalTest(unittest.TestCase):
    def test_higher_threshold_cannot_exceed_lower_threshold(self):
        np.testing.assert_allclose(coherent([[.8,.9,.7],[.2,.1,.8]]),[[.8,.8,.7],[.2,.1,.1]])

    def test_unseen_upper_grade_is_not_invented(self):
        model=OrdinalHead().fit([[0.],[1.],[2.],[3.]],['C','B','A','A'])
        self.assertEqual(model.heads[-1],0.)
        self.assertNotIn('S',model.predict([[100.]]))
        p=model.predict_proba([[0.],[2.],[100.]])
        self.assertTrue((p>=0).all());np.testing.assert_allclose(p.sum(axis=1),np.ones(3))

    def test_constant_class_and_schema_guard(self):
        model=OrdinalHead().fit([[1.],[2.]],['B','B'])
        self.assertEqual(model.predict([[3.]]).tolist(),['B'])
        with self.assertRaises(ValueError):model.predict([[1.,2.]])
        with self.assertRaises(ValueError):coherent([[float('nan'),.2,.1]])


if __name__=='__main__':unittest.main()
