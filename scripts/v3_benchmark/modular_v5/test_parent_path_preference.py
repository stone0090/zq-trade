import unittest
from types import SimpleNamespace
import numpy as np
from .contracts import Context
from .parent_pairwise import design
from .parent_path_preference import features,rank_rows,rank


class ParentPathPreferenceTests(unittest.TestCase):
    def test_actual_features_preserve_original22_and_closed_spans(self):
        bars=[dict(Open=100+i/10,High=101+i/10,Low=99+i/10,Close=100+np.sin(i)+i/10,time=str(i)) for i in range(60)]
        c=Context.freeze(dict(symbol='SYNTHETIC',bars=bars,cutoff='59'),59,'long');pool=[[16,49],[20,49]]
        old=design(c,pool);new=features(c,pool)
        self.assertEqual([s for s,v in old],[s for s,v in new])
        for (_,a),(_,b) in zip(old,new):np.testing.assert_array_equal(a,b[:22]);self.assertEqual(len(b),70)
        with self.assertRaises(ValueError):features(Context.freeze(c.dataset,59,'long',(16,49)),pool)

    def test_utility_and_exact_ties_and_bad_schema(self):
        class Head(list):
            n_features_in_=2
            classes_=np.asarray([False,True])
        h=Head([SimpleNamespace(scale_=np.asarray([2.,1.])),SimpleNamespace(coef_=np.asarray([[2.,-1.]]))])
        rows=[([20,49],[3.,1.]),([16,49],[3.,1.]),([30,49],[0.,3.])]
        r=rank_rows(rows,h);self.assertEqual(r['chosen'],[20,49]);self.assertFalse(r['independence_verified'])
        self.assertEqual(rank_rows([],h)['chosen'],None)
        with self.assertRaises(ValueError):rank_rows([([20,49],[1.,2.,3.])],h)
        with self.assertRaises(ValueError):rank_rows([([20,49],[float('nan'),2.])],h)
        with self.assertRaises(ValueError):rank(object(),[],h)


if __name__=='__main__':unittest.main()
