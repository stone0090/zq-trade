import unittest
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from .forest_control import verify_forest


class ForestControlTest(unittest.TestCase):
    def test_same_data_and_order_reproduce_exact_forest(self):
        rng=np.random.default_rng(7);X=rng.normal(size=(40,3));y=X[:,0]+X[:,1]>.2
        model=RandomForestClassifier(n_estimators=7,max_depth=3,min_samples_leaf=2,random_state=7).fit(X,y)
        self.assertEqual(verify_forest(model,X,y),7)
        with self.assertRaises(AssertionError):verify_forest(model,X[::-1],y[::-1])


if __name__=='__main__':unittest.main()
