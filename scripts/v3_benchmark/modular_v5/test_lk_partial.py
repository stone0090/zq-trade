import unittest
import numpy as np
from .contracts import Context
from .lk_partial import partial,FEATURES
from .lk_saved_candidate import FIELDS
from .lk_posthead import EXTRA


class PartialContourTest(unittest.TestCase):
    def test_missing_local_slots_are_masked_and_posthead_is_observed(self):
        prices=[10-i*.1 for i in range(20)]+[8+i*.2 for i in range(12)]
        ds=dict(bars=[dict(time=str(i),Open=c-.1,High=c+.5,Low=c-.5,Close=c) for i,c in enumerate(prices)])
        r=partial(Context.freeze(ds,31,'long',[0,30],31))
        self.assertEqual(tuple(r['facts']),FEATURES)
        self.assertEqual(r['facts']['local_pullback_present'],0.)
        self.assertEqual(r['observed_fields'],list(EXTRA))
        self.assertEqual(r['unobserved_fields'],list(FIELDS))
        self.assertTrue(all(r['facts'][f]==0. for f in FIELDS))
        self.assertTrue(np.isfinite(list(r['facts'].values())).all())
        self.assertEqual(r['shoulder_coordinates'],'not_inferred')
    def test_unknown_parent_does_not_become_a_zero_observation(self):
        ds=dict(bars=[dict(time=str(i),Open=1.,High=2.,Low=0.,Close=1.) for i in range(20)])
        self.assertIsNone(partial(Context.freeze(ds,19,'long')))
