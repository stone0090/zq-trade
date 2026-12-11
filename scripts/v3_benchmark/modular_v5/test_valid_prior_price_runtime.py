import unittest
import numpy as np
from .contracts import digest
from .valid_prior_price_runtime import PriorClockFacts
from . import clock_measured_gate


class PriorClockRuntimeTests(unittest.TestCase):
    def test_exact17_schema_full_market_key_and_scope_restoration(self):
        ds = dict(bars=[dict(time='0', Close=1.)], cutoff='0')
        coords = [[0, 'long', 1., 1.], [0, 'short', 1., 1.]]
        original = np.zeros((2, 16))
        cache = PriorClockFacts({digest(ds): dict(coords=coords, original16=original,
                                                 extra=np.asarray([0., np.nan]))})
        result = cache.enrich(ds, coords, original)
        self.assertEqual(result.shape, (2, 17))
        np.testing.assert_array_equal(result[:, :16], original)
        self.assertEqual(result[0, 16], 0.)
        self.assertTrue(np.isnan(result[1, 16]))
        for data, pool, raw in (({**ds, 'expected_clock': 0}, coords, original),
                                (ds, coords[::-1], original), (ds, coords, original+1)):
            with self.assertRaises(ValueError):cache.enrich(data, pool, raw)
        before = clock_measured_gate.enrich
        with self.assertRaises(RuntimeError):
            with cache.scope():
                self.assertEqual(clock_measured_gate.enrich(ds, coords, original).shape[1], 17)
                raise RuntimeError('inference sentinel')
        self.assertIs(clock_measured_gate.enrich, before)


if __name__ == '__main__':unittest.main()
