import unittest
import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from .parent_set_loss import fit_cases as original_fit
from .parent_set_loss_extended import fit_cases


class ExtendedSetLossTests(unittest.TestCase):
    def fixture(self,width):
        x=np.zeros((4,width));x[:,0]=[-2.,-1.,1.,2.];old=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500)).fit(x,[False,False,True,True]);return old,[dict(values=x,positive=[False,False,True,True],weight=4.)]

    def test22_factory_exactly_reproduces_original(self):
        old,cases=self.fixture(22);a,p=original_fit(cases,old);b,q=fit_cases(cases,old)
        np.testing.assert_array_equal(a[-1].coef_,b[-1].coef_);self.assertEqual(p,q)

    def test70_is_same_objective_with_corresponding_scaler(self):
        old,cases=self.fixture(70);m,p=fit_cases(cases,old);self.assertTrue(p['success']);self.assertEqual(m.n_features_in_,70)
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(m[0],f),getattr(old[0],f))
        self.assertEqual(m[-1].C,old[-1].C);self.assertLessEqual(p['final_objective'],p['initial_objective']+1e-12)


if __name__=='__main__':unittest.main()
