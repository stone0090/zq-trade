import unittest
from dataclasses import replace
from unittest.mock import patch
from . import research_runtime_v11 as api


class DLRuntimeTest(unittest.TestCase):
    def test_public_path_preserves_underlying_recipe10_and_named_DL_policy(self):
        old=object();head=object();b=api.DLResearchBundle(old,head,'fixture');s={'dataset':{},'sha256':'fixture'}
        with patch.object(api,'candidate_predict',return_value={'grades':{'dl':'C'}}) as call:r=api.predict(s,b)
        call.assert_called_once_with(s,old,head,'no_both');self.assertEqual(r['research_variant'],api.VERSION);self.assertEqual(r['DL_structural_independence'],'not_certified')
        with self.assertRaises(ValueError):api.predict(s,replace(b,variant='other'))
