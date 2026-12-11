import unittest
from unittest.mock import patch
from .contracts import Context
from .pt_input_producer import PTInputProducer


class PTInputBoundaryTest(unittest.TestCase):
    def dataset(self):return dict(bars=[dict(time=str(i),Open=9.,High=10.,Low=8.,Close=9.) for i in range(12)])
    def test_expected_coordinates_are_rejected_before_any_analysis(self):
        producer=PTInputProducer();ds=self.dataset()
        with patch('scripts.v3_benchmark.modular_v5.pt_input_producer.analyze') as analyze:
            for parent,launch in [([0,10],None),(None,11)]:
                with self.assertRaises(ValueError):producer.produce(Context.freeze(ds,11,'long',parent,launch),object())
        analyze.assert_not_called()
    def test_short_and_unknown_modes_are_explicit(self):
        p=PTInputProducer();ctx=Context.freeze(self.dataset(),11,'short')
        self.assertEqual(p.produce(ctx,object()).facts['reason'],'legacy_selector_supports_long_only')
        with self.assertRaises(ValueError):p.produce(ctx,object(),parent_mode='reference')
