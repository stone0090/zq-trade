import unittest
from unittest.mock import patch
import numpy as np
from . import clock_body_runtime as original
from .clock_body_runtime_v2 import BoundBodyHead,predict
from . import test_clock_body_runtime as fixtures


class PublicBodyContractTests(unittest.TestCase):
    def test_adapter17_classifier18_and_exact_transform(self):
        head=BoundBodyHead(fixtures.Model18(),np.zeros((2,17)),[.1,.2]);self.assertEqual(head.n_features_in_,17);self.assertEqual(head.model.n_features_in_,18)
        head.predict_proba(np.zeros((2,17)));self.assertEqual(head.model.seen.shape,(2,18));np.testing.assert_array_equal(head.classes_,[False,True])

    def test_declared_constructor_scope_restores_on_failure(self):
        old=original.BoundBodyHead
        with patch.object(original,'predict',side_effect=RuntimeError('sentinel')):
            with self.assertRaisesRegex(RuntimeError,'sentinel'):predict(None,None,None,None,None,None)
        self.assertIs(original.BoundBodyHead,old)


if __name__=='__main__':unittest.main()
