import unittest
from unittest.mock import patch
from .contracts import Context
from .pt_market_input import PTMarketInput

class PTMarketInputTest(unittest.TestCase):
    def data(self):return dict(bars=[dict(time=str(i),Open=9.,Close=9.,High=10.,Low=8.) for i in range(50)],cutoff='49')
    def test_reference_bounds_and_unknown_modes_rejected_before_analysis(self):
        p=PTMarketInput();ds=self.data()
        with patch('scripts.v3_benchmark.modular_v5.pt_market_input.raw_structure') as raw:
            with self.assertRaises(ValueError):p.produce(Context.freeze(ds,49,'long',[1,48]),object())
            with self.assertRaises(ValueError):p.produce(Context.freeze(ds,49,'long'),object(),pool_mode='given_band')
        raw.assert_not_called()
    def test_short_is_explicit_missing_not_zero_vector(self):
        r=PTMarketInput().produce(Context.freeze(self.data(),49,'short'),object());self.assertEqual(r.status,'missing_evidence');self.assertNotIn('vector',r.facts)
    def test_accepted_parent_extension_applied_once_and_cached(self):
        ctx=Context.freeze(self.data(),49,'long');selector=object();p=PTMarketInput()
        with patch('scripts.v3_benchmark.modular_v5.pt_market_input.raw_structure',return_value={'main':[10,48]}) as raw,patch('scripts.v3_benchmark.modular_v5.pt_market_input.extend_parent',return_value=({'main':None},{'status':'unchanged'})) as extend:
            for _ in range(2):self.assertEqual(p.produce(ctx,selector).status,'missing_evidence')
        raw.assert_called_once();extend.assert_called_once()

if __name__=='__main__':unittest.main()
