import unittest
from dataclasses import replace
from unittest.mock import patch
from .contracts import digest
from . import research_runtime_v9 as api


class RecipeNineContractTest(unittest.TestCase):
    def test_exact_delegation_and_version(self):
        previous=object();b=api.PTObjectResearchBundle(previous,'fixture');s=dict(dataset={},sha256=digest({}))
        with patch.object(api,'predict_candidate',return_value=dict(bar=1)) as call:
            r=api.predict(s,b);call.assert_called_once_with(s,previous);self.assertEqual(r['research_variant'],api.VERSION)

    def test_load_reuses_previous_models(self):
        previous=object()
        with patch.object(api,'load_previous',return_value=previous) as call:
            b=api.load('/fixture','fold-0');call.assert_called_once_with('/fixture','fold-0');self.assertIs(b.previous,previous)

    def test_nonmarket_fields_and_wrong_sha_cannot_reach_candidate(self):
        b=api.PTObjectResearchBundle(object(),'fixture')
        for s in [dict(dataset={},sha256=digest({}),expected_clock=1),dict(dataset=dict(reference='A'),sha256=digest(dict(reference='A'))),dict(dataset={},sha256='changed')]:
            with patch.object(api,'predict_candidate') as call:
                with self.assertRaises(ValueError):api.predict(s,b)
                call.assert_not_called()

    def test_wrong_recipe_rejected(self):
        with self.assertRaises(ValueError):api.predict(dict(dataset={},sha256=digest({})),replace(api.PTObjectResearchBundle(None,'fixture'),variant='other'))
