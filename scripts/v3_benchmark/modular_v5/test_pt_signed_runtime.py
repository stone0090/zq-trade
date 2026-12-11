import unittest
from unittest.mock import patch
from . import pt_signed_runtime as module
from . import pt_pool,entry_assessment,retained_trial_runtime
from .contracts import digest
from .test_lk_observation import dataset
import v5_upper_edge_witness as upper
from core import teacher_v3_runtime as runtime


class SignedPTPolicyTest(unittest.TestCase):
    def test_long_is_exact_old_policy_delegation(self):
        values=({},100,'long',{'pt':'A'},object(),object());answer=object()
        with patch.object(module,'original_review',return_value=answer) as call:
            self.assertIs(module.review(*values,object(),True,'candidate',0),answer)
        call.assert_called_once_with(*values,True,'candidate',0)
    def test_C_S_and_unscored_PT_are_not_overridden(self):
        for grade in ['C','S','不适用','待定']:
            g={'pt':grade};self.assertEqual(module.review({},1,'short',g,{},None,None),(g,{}))
    def test_parent_scope_never_submits_signed_market_to_real_analyzer(self):
        signed=dataset(range(120));snapshot=dict(dataset=signed,sha256=digest(signed));structure={'main':[10,118],'rear':None}
        with patch.object(pt_pool,'analyze',side_effect=AssertionError('not allowed')),patch.object(upper,'analyze',side_effect=AssertionError('not allowed')):
            with module.canonical_parent_scope(signed,structure):
                self.assertEqual(pt_pool.analyze(snapshot,'long')['structure'],structure);self.assertEqual(upper.analyze(snapshot,'long')['structure'],structure);self.assertEqual(runtime.select_structure(snapshot,'long'),structure)
    def test_scopes_restore_after_rejected_inference(self):
        before=(entry_assessment.review,retained_trial_runtime.review,pt_pool.analyze,upper.analyze,runtime.select_structure)
        with patch.object(module,'original_predict',side_effect=ValueError('rejected')):
            with self.assertRaises(ValueError):module.predict({},None)
        self.assertEqual(before,(entry_assessment.review,retained_trial_runtime.review,pt_pool.analyze,upper.analyze,runtime.select_structure))
