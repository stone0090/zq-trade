import unittest
from unittest.mock import patch
import numpy as np
from .contracts import Context
from .test_lk_observation import dataset
from .pt_object_scope import measure,produce
from . import pt_object_scope_runtime as policy
from . import entry_assessment,retained_trial_runtime


class Rank:
    def predict(self,X):return np.zeros(len(X))


class PTObjectScopeTest(unittest.TestCase):
    def test_price_window_scale_and_all45_inputs_exclude_fixed_launch_and_later(self):
        ds=dataset(10+np.sin(np.arange(150)));parent=[20,148];ctx=Context.freeze(ds,149,'long');a=measure(ctx,parent,147,Rank(),'before_launch')
        for bar in ds['bars'][147:]:bar.update(Open=1000.,High=1100.,Low=900.,Close=1050.)
        b=measure(Context.freeze(ds,149,'long'),parent,147,Rank(),'before_launch')
        self.assertEqual(a.result.facts,b.result.facts);self.assertEqual(a.result.spans['price_window'],[20,146]);self.assertEqual(a.result.spans['normalization_window'],[83,146]);self.assertEqual(len(a.result.facts['vector45']),45)
    def test_legacy_price_object_keeps_old_assessment_scale(self):
        ctx=Context.freeze(dataset(10+np.sin(np.arange(150))),149,'long');a=measure(ctx,[20,148],147,Rank(),'assessment_legacy')
        self.assertEqual(a.result.facts['measurement_cutoff'],149);self.assertEqual(a.result.spans['price_window'],[20,148]);self.assertEqual(a.result.spans['normalization_window'],[86,149])
    def test_absent_short_or_too_short_is_explicit_without_grade(self):
        ds=dataset(10+np.sin(np.arange(150)))
        for ctx,parent in [(Context.freeze(ds,149,'long'),None),(Context.freeze(ds,149,'short'),[20,148]),(Context.freeze(ds,149,'long'),[145,148])]:
            r=measure(ctx,parent,147,Rank(),'before_launch').result;self.assertEqual(r.status,'missing_evidence');self.assertIsNone(r.grade)
    def test_public_production_rejects_expected_bounds(self):
        ds=dataset(range(150))
        for parent,launch in [([20,148],None),(None,147)]:
            with self.assertRaises(ValueError):produce(Context.freeze(ds,149,'long',parent,launch),Rank(),'before_launch')
    def test_runtime_restores_bindings_after_rejection(self):
        old=(entry_assessment.review,retained_trial_runtime.review)
        with patch.object(policy,'original_predict',side_effect=ValueError('rejected')):
            with self.assertRaises(ValueError):policy.predict({},None,'before_launch')
        self.assertEqual(old,(entry_assessment.review,retained_trial_runtime.review))
    def test_short_and_unsupported_grade_keep_the_exact_original_policy(self):
        for side,grade in [('short','A'),('long','C'),('long','S'),('long','不适用')]:
            arguments=({},149,side,{'pt':grade},object(),object());sentinel=object()
            with patch.object(policy,'original_review',return_value=sentinel) as call,patch.object(policy,'produce') as producer:
                self.assertIs(policy.review(*arguments,'before_launch'),sentinel)
            call.assert_called_once_with(*arguments,True,'candidate',0);producer.assert_not_called()
