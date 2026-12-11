import unittest
import numpy as np
from .contracts import Context
from .lk_suffix_observations import measure
from .test_lk_observation import dataset


class SuffixObservationTest(unittest.TestCase):
    def test_pivots_remain_typed_and_unselected(self):
        ds=dataset([10,9,8,7,6,5,6,7,8,9,8,7,6.5,7,8,8.3,8.2,8.4,8.3,8.5])
        r=measure(Context.freeze(ds,19,'long',[0,19]));self.assertEqual(r.status,'measured');self.assertIsNone(r.facts['selected_shoulder'])
        self.assertTrue(r.facts['candidates']);self.assertIn('global_median3_minimum',r.facts['candidates'][0]['start_roles'])
        for c in r.facts['candidates']:
            self.assertLessEqual(c['pivot_support'][1],19);self.assertEqual(c['span'][1],19);self.assertGreaterEqual(c['span'][0],r.facts['minimum_bar'])
    def test_missing_parent_does_not_borrow_a_rear_or_reference(self):
        r=measure(Context.freeze(dataset(range(12)),11,'long'));self.assertEqual(r.status,'missing_evidence');self.assertEqual(r.facts['candidates'],[])
    def test_closed_observation_keeps_endpoint_and_explicit_launch_excludes_it(self):
        ds=dataset(10+np.sin(np.arange(45)));a=measure(Context.freeze(ds,39,'long',[0,39]));b=measure(Context.freeze(ds,39,'long',[0,34],35))
        self.assertEqual(a.facts['candidates'][0]['span'][1],39);self.assertEqual(b.facts['candidates'][0]['span'][1],34)
        for row in ds['bars'][35:]:row.update(Open=1e5,Close=1e5,High=1e5+1,Low=1e5-1)
        self.assertEqual(b.facts,measure(Context.freeze(ds,39,'long',[0,34],35)).facts)
    def test_mirror_and_scale_preserve_all_candidate_facts(self):
        ds=dataset(10+np.sin(np.arange(45)));mirror={**ds,'bars':[{**r,'Open':100-3*r['Open'],'Close':100-3*r['Close'],'High':100-3*r['Low'],'Low':100-3*r['High']} for r in ds['bars']]}
        a=measure(Context.freeze(ds,44,'long',[0,44]));b=measure(Context.freeze(mirror,44,'short',[0,44]))
        self.assertEqual(len(a.facts['candidates']),len(b.facts['candidates']))
        for x,y in zip(a.facts['candidates'],b.facts['candidates']):
            self.assertEqual(x['span'],y['span']);self.assertEqual(x['start_roles'],y['start_roles']);np.testing.assert_allclose(list(x['facts'].values()),list(y['facts'].values()),atol=1e-10)
