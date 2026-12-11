import unittest
from unittest.mock import patch
from .pt_temporal_episodes import tests
from .temporal_wide_runtime import episode_scope
from . import parent_wide_seed as fallback


class RelativeTimeEpisodeTest(unittest.TestCase):
    def rows(self):
        rows=[dict(Open=8.,High=8.8,Low=7.,Close=8.) for _ in range(40)]
        for i in (3,5,7,15,30):rows[i]=dict(Open=9.5,High=10.2,Low=9.,Close=9.8)
        return rows
    def test_adjacent_chain_is_one_episode_even_if_last_is_far_from_first(self):
        r=tests(self.rows(),[9.5,10.5],1.)
        self.assertEqual([v['contacts'] for v in r],[[3,5,7],[15],[30]])
        self.assertTrue(all(v['minimum_contact_index_gap']==4 for v in r))
    def test_time_without_physical_departure_does_not_split(self):
        rows=self.rows()
        for r in rows[8:15]:r['High']=9.1
        self.assertEqual(tests(rows,[9.5,10.5],1.)[0]['contacts'],[3,5,7,15])
    def test_only_new_fallback_dependency_is_patched_and_restored(self):
        from . import parent_pt_reactions
        from . import pt_retained_witness
        old=fallback.completed_tests;other=parent_pt_reactions.completed_tests;witness=pt_retained_witness.measured_tests
        with self.assertRaises(RuntimeError):
            with episode_scope():
                self.assertIs(fallback.completed_tests,tests)
                self.assertIs(parent_pt_reactions.completed_tests,other)
                self.assertIs(pt_retained_witness.measured_tests,witness)
                raise RuntimeError('fixture')
        self.assertIs(fallback.completed_tests,old)
