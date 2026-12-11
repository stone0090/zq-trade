import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch,Mock
import numpy as np
from .contracts import digest
from . import research_runtime_v10 as api,clock_measured_gate as gate


class RecipeTenContractTest(unittest.TestCase):
    def test_exact_gate_delegation_and_version(self):
        previous=object();head=object();b=api.ClockResearchBundle(previous,head,'fixture');s=dict(dataset={},sha256=digest({}))
        with patch.object(api,'predict_candidate',return_value=dict(bar=1)) as call:
            r=api.predict(s,b);call.assert_called_once_with(s,previous,head);self.assertEqual(r['research_variant'],api.VERSION)

    def test_wrong_named_or_missing_schema_rejected(self):
        with patch.object(api,'load_previous',return_value=None),patch.object(api.joblib,'load',return_value={'extra_feature':'direction','missing':'native_nan'}):
            with self.assertRaisesRegex(ValueError,'numeric-tie'):api.load('/fixture','fold-0')

    def test_wrong_recipe_and_nonmarket_inputs_rejected(self):
        b=api.ClockResearchBundle(None,None,'fixture');s=dict(dataset={},sha256=digest({}))
        with self.assertRaises(ValueError):api.predict(s,replace(b,variant='other'))
        for request in [{**s,'expected_clock':1},dict(dataset={'reference':'A'},sha256=digest({'reference':'A'})),{**s,'sha256':'changed'}]:
            with patch.object(api,'predict_candidate') as call:
                with self.assertRaises(ValueError):api.predict(request,b)
                call.assert_not_called()

    def test_observed_public_gate_forwards_complete_recipe9_branch(self):
        old=np.array([[.2,.8],[.7,.3]]);new=np.array([[.6,.4],[.1,.9]]);base=SimpleNamespace(original=({'locator':Mock(predict_proba=Mock(return_value=old))},));bundle=base
        for _ in range(4):bundle=SimpleNamespace(previous=bundle)
        X=np.zeros((2,16));Z=np.column_stack((X,[np.nan,0.]));coords=[(60,'long',1,1),(70,'short',1,1)];installed=object();head=Mock(predict_proba=Mock(return_value=new));s=dict(dataset={},sha256=digest({}))
        with patch.object(gate,'proposals',return_value=(coords,X)),patch.object(gate,'enrich',return_value=Z),patch.object(gate,'install_clock',return_value=installed) as install,patch.object(gate,'previous_predict',return_value=dict(bar=70,direction='short')) as call:
            r=gate.predict(s,bundle,head)
        install.assert_called_once_with(bundle,X,new);call.assert_called_once_with(s,installed);self.assertTrue(r['clock_evidence_gate']['apply_augmented']);self.assertEqual(r['clock_evidence_gate']['selected_clock'],[70,'short'])
