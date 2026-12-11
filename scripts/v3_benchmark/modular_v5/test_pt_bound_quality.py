import unittest
import numpy as np
from .contracts import Context
from .pt_bound_quality import assess,BoundProbabilities


class Model:
    classes_=np.asarray(['A','B'])
    def predict_proba(self,X):
        assert np.asarray(X).shape[1]==35
        return np.asarray([[.6,.4] for _ in X])


class BoundPTQualityTest(unittest.TestCase):
    def dataset(self):return dict(bars=[dict(time=str(i),Open=9.+.1*np.sin(i),High=10.+.1*np.sin(i),Low=8.5,Close=9.1+.1*np.sin(i)) for i in range(30)])
    def test_only_closed_object_window_enters_independent35_features(self):
        ds=self.dataset();a=assess(Context.freeze(ds,29,'long',[3,24],25),[9.8,10.1],Model())
        for r in ds['bars'][25:]:r.update(Open=1e5,High=1e5+1,Low=1e5-1,Close=1e5)
        b=assess(Context.freeze(ds,29,'long',[3,24],25),[9.8,10.1],Model())
        self.assertEqual(a.facts,b.facts);self.assertEqual(a.grade,'A')
        self.assertEqual(len(a.facts['vector']),35)
    def test_reviewer_cannot_silently_switch_to_another_object(self):
        h=BoundProbabilities(['A','B'],[.6,.4],np.zeros(35))
        self.assertEqual(h.predict(np.zeros((1,66)))[0],'A')
        wrong=np.zeros((1,66));wrong[0,5]=1.
        with self.assertRaises(AssertionError):h.predict_proba(wrong)
