import unittest
from dataclasses import replace
from unittest.mock import patch
from . import research_runtime_v5 as api
from . import lk_shallow_runtime as candidate
import v5_joint_replay as joint


class RecipeFiveContractTest(unittest.TestCase):
    def test_version_and_exact_delegate_arguments(self):
        previous=object();head=object();kernel=object();bundle=api.LKResearchBundle(previous,head,kernel,'fixture');snapshot={'dataset':{},'sha256':'fixture'}
        with patch.object(api,'predict_candidate',return_value={'bar':2,'direction':'long'}) as call:
            r=api.predict(snapshot,bundle);call.assert_called_once_with(snapshot,previous,head,kernel);self.assertEqual(r['research_variant'],api.VERSION)
        with self.assertRaises(ValueError):api.predict(snapshot,replace(bundle,variant='other'))
    def test_candidate_scope_restores_feature_and_score_bindings_on_failure(self):
        features=joint.case_features;score=joint.score_entry
        with patch.object(candidate,'original_predict',side_effect=ValueError('input rejected')):
            with self.assertRaisesRegex(ValueError,'input rejected'):candidate.predict({},None,None,None)
        self.assertIs(joint.case_features,features);self.assertIs(joint.score_entry,score)
