import unittest
import numpy as np
from .pt_pool import confirmed_groups,extend_options,ORIGINAL_OPTIONS


class PTPoolTest(unittest.TestCase):
    def rows(self):
        # More frequent inner reactions must not erase the less frequent outer.
        closes=[10,14,10,12,10,12,10,14,10,12,10,12,10]
        return [dict(Open=x-.05,Close=x,High=x+.1,Low=x-.1) for x in closes]

    def test_confirmed_outer_and_inner_groups_both_retained(self):
        groups=confirmed_groups(self.rows(),wick=True)
        self.assertTrue(any(abs(g['level']-14.1)<1e-6 for g in groups))
        self.assertTrue(any(abs(g['level']-12.1)<1e-6 for g in groups))
        self.assertTrue(all(g['bars'][-1]<len(self.rows())-1 for g in groups))

    def test_original_options_are_an_identical_prefix(self):
        rows=self.rows();base,u=ORIGINAL_OPTIONS(rows,rows[:-1],[12.,12.2],(0,11),True)
        new,v=extend_options(rows,rows[:-1],[12.,12.2],(0,11),True)
        self.assertEqual(u,v);self.assertEqual(base,new[:len(base)])
        self.assertEqual(len(new),len({x['center'] for x in new}))

    def test_unconfirmed_last_peak_is_not_a_reaction_group(self):
        rows=self.rows()[:8]
        self.assertFalse(any(g['level']>14. for g in confirmed_groups(rows,True)))

    def test_price_scale_preserves_group_roles(self):
        rows=self.rows();other=[{k:3*v+20 for k,v in b.items()} for b in rows]
        a=confirmed_groups(rows,True);b=confirmed_groups(other,True)
        self.assertEqual([g['bars'] for g in a],[g['bars'] for g in b])
        np.testing.assert_allclose([g['level']*3+20 for g in a],[g['level'] for g in b])
