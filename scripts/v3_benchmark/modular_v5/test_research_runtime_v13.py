import unittest
from unittest.mock import Mock,patch
import numpy as np
from . import research_runtime_v13 as r

class Runtime13Test(unittest.TestCase):
    def test_delegates_only_prior11_classifier_to_complete_previous_recipe(self):
        m=Mock();m.n_features_in_=11;m.classes_=np.array(['A','B']);bundle=r.TYResearchBundle('full_recipe12',m,'fold-1');snapshot={'dataset':'market','sha256':'sha'}
        with patch.object(r,'ty_predict',return_value={'bar':5}) as predict:
            out=r.predict(snapshot,bundle)
        a=predict.call_args.args;self.assertIs(a[0],snapshot);self.assertEqual(a[1],'full_recipe12');self.assertIs(a[2].model,m);self.assertEqual(a[2].policy,'prior11');self.assertEqual(out['research_variant'],r.VERSION);self.assertEqual(out['TY_candidate_independence'],'not_certified')
    def test_wrong_version_is_rejected(self):
        with self.assertRaises(ValueError):r.predict({},r.TYResearchBundle(None,None,'development','other'))

if __name__=='__main__':unittest.main()
