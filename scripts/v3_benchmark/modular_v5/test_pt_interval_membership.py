import unittest
from types import SimpleNamespace
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from .pt_interval_membership import fit,ProbabilityCost


class IntervalMembershipTests(unittest.TestCase):
    def test_classifier_preserves_geometry_and_weighted_case_mass(self):
        original=RandomForestRegressor(n_estimators=8,max_depth=3,min_samples_leaf=2,max_features=1.,random_state=421,n_jobs=1)
        X=np.arange(24).reshape(12,2);inside=[False]*6+[True]*6;weights=[1/6]*12
        m=fit(original,X,inside,weights)
        for k,v in original.get_params().items():
            if k!='criterion':self.assertEqual(m.get_params()[k],v)
        self.assertIsNone(m.class_weight)
        self.assertEqual(m.criterion,'gini')
        self.assertEqual(ProbabilityCost(m).predict(X).shape,(12,))

    def test_cost_direction_and_schema_and_missing_class_rejected(self):
        model=SimpleNamespace(classes_=np.asarray([False,True]),n_features_in_=2,predict_proba=lambda X:np.asarray([[.9,.1],[.2,.8]]))
        c=ProbabilityCost(model);np.testing.assert_array_equal(c.predict([[0,1],[2,3]]),[-.1,-.8])
        with self.assertRaises(ValueError):c.predict([[1,2,3]])
        with self.assertRaises(ValueError):c.predict([[float('nan'),0]])
        with self.assertRaises(ValueError):ProbabilityCost(SimpleNamespace(classes_=np.asarray([False])))
        with self.assertRaises(ValueError):ProbabilityCost(SimpleNamespace(classes_=np.asarray(['A','B'])))


if __name__=='__main__':unittest.main()
