import unittest
from dataclasses import replace
from unittest.mock import patch
from . import research_runtime_v12 as api


class BridgeRuntimeTest(unittest.TestCase):
    def test_public_route_pins_closed_price_bridge_and_preserves_underlying_models(self):
        previous=object();b=api.BridgeResearchBundle(previous,'fixture');s={'dataset':{},'sha256':'fixture'}
        with patch.object(api,'candidate_predict',return_value={'grades':{'dl':'S'}}) as call:r=api.predict(s,b)
        call.assert_called_once_with(s,previous,'close_bridge');self.assertEqual(r['research_variant'],api.VERSION);self.assertEqual(r['DL_structural_independence'],'not_certified')
        with self.assertRaises(ValueError):api.predict(s,replace(b,variant='other'))
