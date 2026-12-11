import unittest
from dataclasses import replace
from unittest.mock import patch
from .research_runtime_v6 import CResearchBundle
from . import research_runtime_v7 as api


class RecipeSevenContractTest(unittest.TestCase):
    def test_version_and_exact_delegation(self):
        previous=object();head=object();bundle=CResearchBundle(previous,head,'fixture',api.VERSION);snapshot={'dataset':{},'sha256':'fixture'}
        with patch.object(api,'predict_candidate',return_value={'bar':1}) as call:
            r=api.predict(snapshot,bundle);call.assert_called_once_with(snapshot,previous,head);self.assertEqual(r['research_variant'],api.VERSION)
        with self.assertRaises(ValueError):api.predict(snapshot,replace(bundle,variant='other'))
    def test_wrong_named_schema_is_rejected_at_load(self):
        with patch.object(api,'load_previous',return_value=None),patch.object(api.joblib,'load',return_value={'features':['gap']*15,'target':'C_vs_nonC'}):
            with self.assertRaisesRegex(ValueError,'partial15'):api.load('/not-used','fixture')
