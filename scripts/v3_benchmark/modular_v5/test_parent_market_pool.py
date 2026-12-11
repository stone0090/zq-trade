import unittest
from unittest.mock import patch
import numpy as np
from .contracts import Context
from .parent_market_pool import ParentMarketPool


class ParentMarketPoolTests(unittest.TestCase):
    def data(self):return dict(symbol='SYNTHETIC',bars=[dict(Open=10,High=11,Low=9,Close=10,time=str(i)) for i in range(30)],cutoff='29')

    def test_no_expected_context_and_short_history_explicit(self):
        ds=self.data();p=ParentMarketPool()
        with patch('scripts.v3_benchmark.modular_v5.parent_market_pool.raw_select') as called:
            with self.assertRaises(ValueError):p.produce(Context.freeze(ds,29,'long',(8,28)))
            self.assertEqual(p.produce(Context.freeze(ds,10,'long')).status,'missing_evidence');called.assert_not_called()

    def test_closed_cache_and_named_market_schema(self):
        ds=self.data();c=Context.freeze(ds,29,'long');p=ParentMarketPool();row=([8,28],np.arange(22,dtype=float));root='scripts.v3_benchmark.modular_v5.parent_market_pool.'
        with patch(root+'raw_select',return_value=dict(main=[8,29],rear=None)) as called,patch(root+'legacy_features',return_value=({},[8,8,8])),patch(root+'parent_candidates',return_value=[]),patch(root+'raw_candidates',return_value=[row]),patch(root+'design',return_value=[row]):
            r=p.produce(c);self.assertEqual(r.status,'measured');self.assertIsNone(r.grade);self.assertEqual(len(r.facts['candidates'][0]['features22']),22)
            ds['bars'].append(dict(Open=0,High=1e8,Low=-1e8,Close=0,time='future'));self.assertIs(p.produce(Context.freeze(ds,29,'long')),r);self.assertEqual(called.call_count,1)


if __name__=='__main__':unittest.main()
