import unittest
import numpy as np
from .contracts import Context
from .pt_episodes import tests,measure
from .pt_episode_trial import episode_scope
from . import pt_retained_witness as witness


class CloseEpisodeTest(unittest.TestCase):
    def rows(self):
        values=[(9.,9.2,8.9,9.),(9.6,10.1,9.5,9.95),(9.5,9.6,9.,9.6),
            (9.7,10.05,9.6,9.9),(9.,9.1,8.8,8.9),(9.,9.2,8.8,9.),
            (9.7,10.1,9.6,9.9),(9.,9.1,8.8,8.9)]
        return [dict(time=str(i),Open=o,High=h,Low=l,Close=c) for i,(o,h,l,c) in enumerate(values)]
    def test_shallow_close_retreat_keeps_two_contacts_in_one_episode(self):
        events=tests(self.rows(),[9.95,10.05],.3)
        self.assertEqual([r['contacts'] for r in events],[[1,3],[6]])
        self.assertEqual([r['peak'] for r in events],[1,6])
    def test_deep_wick_alone_does_not_split_contacts(self):
        rows=self.rows();rows[2]['Low']=5.
        self.assertEqual(tests(rows,[9.95,10.05],.3)[0]['contacts'],[1,3])
        rows[2]['Close']=9.3
        self.assertEqual([r['contacts'] for r in tests(rows,[9.95,10.05],.3)],[[1],[3],[6]])
    def test_mirror_and_scale(self):
        rows=self.rows();ds=dict(bars=rows);a=measure(Context.freeze(ds,7,'long',[0,7]),[9.95,10.05])
        mirror={**ds,'bars':[{**r,'Open':100-3*r['Open'],'Close':100-3*r['Close'],
            'High':100-3*r['Low'],'Low':100-3*r['High']} for r in rows]}
        b=measure(Context.freeze(mirror,7,'short',[0,7]),[69.85,70.15])
        self.assertEqual([r['contacts'] for r in a.facts['events']],[r['contacts'] for r in b.facts['events']])
        np.testing.assert_allclose([r['depth'] for r in a.facts['events']],[r['depth'] for r in b.facts['events']],atol=1e-10)
    def test_closed_parent_only_and_scope_restored_after_failure(self):
        ds=dict(bars=self.rows());a=measure(Context.freeze(ds,7,'long',[0,6],7),[9.95,10.05])
        ds['bars'][7].update(Open=1e5,High=1e5,Low=1e5,Close=1e5)
        self.assertEqual(a.facts,measure(Context.freeze(ds,7,'long',[0,6],7),[9.95,10.05]).facts)
        old=witness.measured_tests
        with self.assertRaises(RuntimeError):
            with episode_scope():
                self.assertIs(witness.measured_tests,tests);raise RuntimeError('fixture')
        self.assertIs(witness.measured_tests,old)
