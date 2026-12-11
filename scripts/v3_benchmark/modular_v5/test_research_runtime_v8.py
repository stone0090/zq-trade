import unittest
from dataclasses import replace
from unittest.mock import patch
from . import research_runtime_v8 as api
from .lk_ab_partial_module import assess
from .contracts import Context
from .test_lk_ab_partial_runtime import ABModel
from .test_lk_observation import dataset


class RecipeEightContractTest(unittest.TestCase):
    def test_exact_delegation_and_version(self):
        previous=object();head=object();bundle=api.ABResearchBundle(previous,head,'fixture');snapshot={'dataset':{},'sha256':'fixture'}
        with patch.object(api,'predict_candidate',return_value={'bar':1}) as call:
            r=api.predict(snapshot,bundle);call.assert_called_once_with(snapshot,previous,head,'partial15');self.assertEqual(r['research_variant'],api.VERSION)
        with self.assertRaises(ValueError):api.predict(snapshot,replace(bundle,variant='other'))
    def test_wrong_named_schema_is_rejected(self):
        with patch.object(api,'load_previous',return_value=None),patch.object(api.joblib,'load',return_value={'features':['gap']*15,'target':'A_vs_B','policy':'partial15'}):
            with self.assertRaisesRegex(ValueError,'partial15'):api.load('/not-used','fixture')
    def test_standalone_missing_parent_and_local_mask(self):
        ds=dataset([10-i*.1 for i in range(20)]+[8+i*.2 for i in range(12)])
        missing=assess(Context.freeze(ds,31,'long'),ABModel());self.assertEqual(missing.status,'missing_evidence');self.assertIsNone(missing.grade)
        context=Context.freeze(ds,31,'long',[0,31]);r=assess(context,ABModel())
        self.assertEqual(r.grade,'A');self.assertEqual(r.facts['observation']['facts']['local_pullback_present'],0.)
        self.assertEqual(assess(context,ABModel(),'complete15').status,'measured')
