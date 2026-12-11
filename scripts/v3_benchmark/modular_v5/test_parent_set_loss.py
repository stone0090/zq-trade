import unittest
import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from .parent_set_loss import loss_gradient,fit_cases


class ParentSetLossTests(unittest.TestCase):
    def groups(self):return [(np.asarray([[0.,1.],[2.,0.],[-1.,3.]]),np.asarray([True,True,False]),4.),(np.asarray([[2.,1.],[0.,-2.]]),np.asarray([False,True]),9.)]

    def test_analytic_gradient_against_central_differences(self):
        w=np.asarray([.3,-.2]);f,g=loss_gradient(w,self.groups(),.2);numeric=[]
        for i in range(2):
            step=np.zeros(2);step[i]=1e-6;numeric.append((loss_gradient(w+step,self.groups(),.2)[0]-loss_gradient(w-step,self.groups(),.2)[0])/2e-6)
        np.testing.assert_allclose(g,numeric,rtol=1e-7,atol=1e-8)

    def test_multiple_positive_and_permutation_and_common_offset(self):
        groups=self.groups();w=np.asarray([.3,-.2]);f,g=loss_gradient(w,groups,.2)
        shifted=[(X+np.asarray([7.,-3.]),good,mass) for X,good,mass in groups];permuted=[(X[::-1],good[::-1],mass) for X,good,mass in groups]
        for alt in (shifted,permuted):
            q,h=loss_gradient(w,alt,.2);self.assertAlmostEqual(q,f,places=12);np.testing.assert_allclose(h,g,rtol=1e-12,atol=1e-12)

    def test_frozen_scaler_convergence_and_invalid_masks(self):
        x=np.zeros((4,22));x[:,0]=[-2.,-1.,1.,2.];old=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500)).fit(x,[False,False,True,True]);cases=[dict(values=x,positive=[False,False,True,True],weight=4.)]
        model,proof=fit_cases(cases,old);self.assertTrue(proof['success']);self.assertLessEqual(proof['final_objective'],proof['initial_objective']+1e-12);self.assertEqual(model.n_features_in_,22)
        for field in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(model[0],field),getattr(old[0],field))
        self.assertGreater(model.decision_function(x)[-1],model.decision_function(x)[0])
        for mask in ([False]*4,[True]*4,[False,True]):
            with self.assertRaises(ValueError):fit_cases([dict(values=x,positive=mask,weight=4.)],old)


if __name__=='__main__':unittest.main()
