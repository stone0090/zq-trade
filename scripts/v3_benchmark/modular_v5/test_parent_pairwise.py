import unittest
from unittest.mock import patch
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .contracts import Context
from .parent_pairwise import rank,design


class ParentPairwiseTest(unittest.TestCase):
    def context(self):
        ds=dict(symbol='TEST',bars=[dict(time=str(i),Open=10.,High=11.,Low=9.,Close=10.) for i in range(20)])
        return Context.freeze(ds,19,'long')

    def test_utility_order_equals_pairwise_preference(self):
        vectors=np.array([[0.,1.],[2.,2.],[4.,-.2]])
        differences=np.array([vectors[2]-vectors[0],vectors[2]-vectors[1],vectors[1]-vectors[0]])
        head=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500))
        head.fit(np.r_[differences,-differences],[True]*3+[False]*3)
        rows=[([i,19],v) for i,v in enumerate(vectors)]
        with patch('scripts.v3_benchmark.modular_v5.parent_pairwise.design',return_value=rows):
            r=rank(self.context(),[p for p,v in rows],head)
        strength=[min(head.predict_proba([v-w])[0,1] for j,w in enumerate(vectors) if i!=j) for i,v in enumerate(vectors)]
        self.assertEqual(r['chosen'],rows[int(np.argmax(strength))][0])
        self.assertFalse(r['independence_verified'])

    def test_future_candidate_rejected(self):
        with self.assertRaises(ValueError):design(self.context(),[[7,20]])
