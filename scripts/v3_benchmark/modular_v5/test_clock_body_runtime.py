import unittest
from dataclasses import dataclass
from unittest.mock import patch
import numpy as np
from .clock_body_runtime import BoundBodyHead,install
from .clock_measured_gate import choose


class Model18:
    n_features_in_=18
    classes_=np.asarray([False,True])
    def predict_proba(self,X):
        self.seen=X.copy();p=1/(1+np.exp(-X[:,-1]));return np.c_[1-p,p]


@dataclass(frozen=True)
class Node:
    previous:object
    TY_model:object


class BodyRuntimeTests(unittest.TestCase):
    def test_derived18_schema_preserves_raw17_and_rejects_reordered_rows(self):
        X=np.zeros((2,17));X[0,16]=np.nan;model=Model18();head=BoundBodyHead(model,X,[.2,.7]);p=head.predict_proba(X)
        np.testing.assert_array_equal(model.seen[:,:17],X);np.testing.assert_array_equal(model.seen[:,17],[.2,.7]);self.assertEqual(p.shape,(2,2))
        with self.assertRaises(ValueError):head.predict_proba(X[::-1])
        # A finite body fact does not turn a missing old price object into an
        # observed one. The unchanged gate must inspect column16.
        old=np.asarray([[.2,.8],[.8,.2]]);new=np.asarray([[.1,.9],[.8,.2]])
        self.assertEqual(choose(old,new,X[:,16])['index'],0);self.assertFalse(choose(old,new,X[:,16])['apply_augmented'])

    def test_only_original17_clock_head_container_is_replaced(self):
        old12=object();TY=object();bundle=Node(Node(old12,TY),TY);head=BoundBodyHead(Model18(),np.zeros((1,17)),[.1]);new12=object()
        self.assertIs(install(bundle,None),bundle)
        with patch('scripts.v3_benchmark.modular_v5.clock_body_runtime.install_clocks',return_value=new12) as call:
            updated=install(bundle,head);self.assertIs(updated.TY_model,TY);self.assertIs(updated.previous.TY_model,TY);self.assertIs(updated.previous.previous,new12);call.assert_called_once_with(old12,head17=head)


if __name__=='__main__':unittest.main()
