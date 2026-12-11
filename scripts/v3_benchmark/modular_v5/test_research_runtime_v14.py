import unittest
from unittest.mock import Mock,patch
from . import research_runtime_v14 as r
from .research_runtime_v13 import TYResearchBundle

class Runtime14Test(unittest.TestCase):
    def test_inference_keeps_previous_recipe_and_replaces_only_TY_model(self):
        old=TYResearchBundle('complete_recipe12','old_TY','fold-1');new=Mock();b=r.TYGradeResearchBundle(old,new,'fold-1');snapshot={'dataset':'market','sha256':'sha'}
        with patch.object(r,'prior_predict',return_value={'bar':8}) as predict:out=r.predict(snapshot,b)
        a=predict.call_args.args;self.assertIs(a[0],snapshot);self.assertEqual(a[1].previous,old.previous);self.assertIs(a[1].TY_model,new);self.assertEqual(a[1].profile,old.profile);self.assertEqual(out['research_variant'],r.VERSION);self.assertEqual(out['TY_maturity'],'not_certified')
    def test_wrong_version_fails(self):
        with self.assertRaises(ValueError):r.predict({},r.TYGradeResearchBundle(None,None,'development','other'))

if __name__=='__main__':unittest.main()
