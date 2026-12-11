import unittest
from unittest.mock import Mock
import numpy as np
from .contracts import ModuleResult
from .lk_partial import FEATURES as ORIGINAL
from .lk_trough_order import FEATURES
from .lk_trough_order_runtime import BoundOrderHead, install


class TroughRuntimeTests(unittest.TestCase):
    def fixture(self,status='measured',value=0.):
        old=Mock(classes_=np.array(['A','B']),predict_proba=Mock(return_value=np.array([[.3,.7]])))
        model=Mock(n_features_in_=16,classes_=np.array(['A','B']),predict_proba=Mock(return_value=np.array([[.8,.2]])))
        obs=dict(facts=dict.fromkeys(ORIGINAL,0.))
        result=ModuleResult('lk','current','test',status,
                            dict(value=value,observation=dict(facts=dict(zip(FEATURES,[0.]*15+[value])))),{})
        state=dict(result=result,old_observation=obs,context_key='current')
        return BoundOrderHead(model,old,state),model,old,state

    def test_measured_zero_uses16_but_missing_falls_back_to15(self):
        head,model,old,state=self.fixture();self.assertEqual(head.predict_proba(np.zeros((1,15)))[0,0],.8)
        model.predict_proba.assert_called_once();old.predict_proba.assert_not_called()
        head,model,old,state=self.fixture('missing_evidence',None)
        self.assertEqual(head.predict_proba(np.zeros((1,15)))[0,0],.3)
        old.predict_proba.assert_called_once();model.predict_proba.assert_not_called()

    def test_foreign_fact_wrong_vector_or_schema_is_rejected(self):
        head,model,old,state=self.fixture()
        with self.assertRaises(AssertionError):head.predict_proba(np.ones((1,15)))
        state['context_key']='foreign'
        with self.assertRaises(ValueError):head.predict_proba(np.zeros((1,15)))
        model.n_features_in_=17
        with self.assertRaises(ValueError):BoundOrderHead(model,old,state)
        bundle=object();self.assertIs(install(bundle,None,{}),bundle)


if __name__=='__main__':unittest.main()
