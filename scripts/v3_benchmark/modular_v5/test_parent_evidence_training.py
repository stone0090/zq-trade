import unittest
import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from .parent_evidence_training import paired_cases,fit_frozen_scaler


class EvidenceTrainingTests(unittest.TestCase):
    def vectors(self,values):
        x=np.zeros((len(values),22));x[:,0]=values;return x

    def test_equal_original_mass_despite_unknown_negative_removal(self):
        cases=[dict(n=1,positive=self.vectors([2,3]),negative=self.vectors([-1,0]),mass=12.),dict(n=2,positive=self.vectors([1]),negative=self.vectors([-2]),mass=8.)]
        X,y,w,ids=paired_cases(cases);self.assertEqual(len(y),10);np.testing.assert_array_equal(X[:5],-X[5:]);self.assertAlmostEqual(w.sum(),20.)
        for n,mass in ((1,12.),(2,8.)):self.assertAlmostEqual(sum(v for k,v in zip(ids,w) if k==n),mass)
        cases[0]['negative']=self.vectors([-1]);_,_,q,who=paired_cases(cases)
        for n,mass in ((1,12.),(2,8.)):self.assertAlmostEqual(sum(v for k,v in zip(who,q) if k==n),mass)

    def test_frozen_source_scaler_and_classifier_params(self):
        x=self.vectors([-2,-1,1,2]);old=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500)).fit(x,[False,False,True,True]);X,y,w,_=paired_cases([dict(n=1,positive=x[2:],negative=x[:2],mass=8.)]);m,p=fit_frozen_scaler(old,X,y,w)
        self.assertTrue(p['converged']);self.assertEqual(m[-1].get_params(),old[-1].get_params())
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(m[0],f),getattr(old[0],f))
        with self.assertRaises(ValueError):paired_cases([])


if __name__=='__main__':unittest.main()
