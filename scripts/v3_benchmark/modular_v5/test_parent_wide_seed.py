import unittest
from unittest.mock import patch
from .parent_wide_seed import select


class Rank:
    def predict(self,X):return [0.]*len(X)


class WideSeedTest(unittest.TestCase):
    def fixture(self):
        rows=[dict(Open=8.,High=8.8,Low=7.,Close=8.) for _ in range(111)]
        for i in (3,33,70):rows[i]=dict(Open=9.5,High=10.2,Low=9.,Close=9.8)
        rows[-1]=dict(Open=9.,High=11.5,Low=8.8,Close=11.)
        snapshot=dict(dataset=dict(bars=rows))
        pair=([dict(center=10.,x=[0.])],1.)
        return snapshot,dict(main=[80,110],rear=None),dict(status='unchanged',target_center=8.,unit=1.),pair
    def test_new_context_starts_at_first_completed_test_not_approach_trough(self):
        s,a,t,pair=self.fixture()
        with patch('scripts.v3_benchmark.modular_v5.parent_wide_seed.prepare_expanded',return_value=pair):r,trace=select(s,'long',a,t,Rank())
        self.assertEqual(r['main'],[3,110]);self.assertEqual(r['rear'],a['rear'])
        self.assertEqual(trace['proof_window'][1],109)
        self.assertTrue(all(e['peak']<trace['launch'] for e in trace['events']))
    def test_already_extended_context_is_kept(self):
        s,a,t,pair=self.fixture();t['status']='earlier_same_band_reactions'
        with patch('scripts.v3_benchmark.modular_v5.parent_wide_seed.prepare_expanded') as prepare:r,_=select(s,'long',a,t,Rank())
        prepare.assert_not_called();self.assertEqual(r,a)
    def test_wide_object_must_be_crossed_by_actual_launch_body(self):
        s,a,t,pair=self.fixture();s['dataset']['bars'][-1].update(Open=10.8,Close=11.5)
        with patch('scripts.v3_benchmark.modular_v5.parent_wide_seed.prepare_expanded',return_value=pair):r,_=select(s,'long',a,t,Rank())
        self.assertEqual(r,a)
