import unittest
from dataclasses import replace
from unittest.mock import patch
from . import research_runtime_v6 as api


class RecipeSixContractTest(unittest.TestCase):
    def test_version_and_exact_delegate_arguments(self):
        previous=object();head=object();bundle=api.CResearchBundle(previous,head,'fixture');snapshot={'dataset':{},'sha256':'fixture'}
        with patch.object(api,'predict_candidate',return_value={'bar':2,'direction':'long'}) as call:
            r=api.predict(snapshot,bundle);call.assert_called_once_with(snapshot,previous,head);self.assertEqual(r['research_variant'],api.VERSION)
        with self.assertRaises(ValueError):api.predict(snapshot,replace(bundle,variant='other'))
    def test_other15_column_model_is_rejected_during_load(self):
        wrong={'features':['gap_transport']*15,'target':'C_vs_nonC'}
        with patch.object(api,'load_previous',return_value=None),patch.object(api.joblib,'load',return_value=wrong):
            with self.assertRaisesRegex(ValueError,'partial15'):api.load('/not-used','fixture')
