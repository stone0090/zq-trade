import unittest
import numpy as np
from .contracts import digest
from .parent_evidence_clock_cache import CachedClockFacts


class ClockFactCacheTests(unittest.TestCase):
    def test_missing_values_exact_and_return_isolated(self):
        ds={'bars':[]};coords=[[40,'long'],[41,'short']];old=np.arange(32).reshape(2,16);cache=CachedClockFacts({digest(ds):dict(coords=coords,original16=old.copy(),extra=np.asarray([np.nan,.75]),source='synthetic')})
        a=cache.enrich(ds,coords,old);self.assertTrue(np.isnan(a[0,-1]));self.assertEqual(a[1,-1],.75);np.testing.assert_array_equal(a[:,:16],old);a[0,0]=999;self.assertEqual(cache.enrich(ds,coords,old)[0,0],0)

    def test_mismatched_market_candidates_or_original_values_rejected(self):
        ds={'bars':[]};coords=[[40,'long']];old=np.zeros((1,16));cache=CachedClockFacts({digest(ds):dict(coords=coords,original16=old.copy(),extra=np.asarray([.2]),source='synthetic')})
        for data,cs,X in (({'bars':[1]},coords,old),(ds,[[41,'long']],old),(ds,coords,old+1)):
            with self.assertRaises(ValueError):cache.enrich(data,cs,X)


if __name__=='__main__':unittest.main()
