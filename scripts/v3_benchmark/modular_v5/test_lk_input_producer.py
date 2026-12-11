import unittest
from unittest.mock import patch
from types import SimpleNamespace
from .contracts import Context
from .lk_input_producer import LKInputProducer
from .lk_saved_candidate import FIELDS
from .test_lk_observation import dataset


class LKProducerContractTest(unittest.TestCase):
    def test_given_parent_or_launch_is_rejected_before_production(self):
        producer=LKInputProducer(None);ds=dataset(range(45))
        for parent,launch in [([0,39],None),(None,40)]:
            with self.assertRaises(ValueError):producer.produce(Context.freeze(ds,44,'long',parent,launch),None)
    def test_missing_main_cannot_borrow_a_rear(self):
        ctx=Context.freeze(dataset(range(45)),44,'short');structure=dict(main=None,rear=[10,40])
        with patch('scripts.v3_benchmark.modular_v5.lk_input_producer.runtime.select_structure',return_value=structure):
            r=LKInputProducer(None).produce(ctx,None)
        self.assertEqual(r.status,'missing_evidence');self.assertIsNone(r.facts['observation']);self.assertEqual(r.spans['rear_hypothesis'],[10,40]);self.assertNotIn('vector',r.facts)
    def test_only_closed_prefix_reaches_kernel_and_original_schema_is_preserved(self):
        ds=dataset([10+i*.01 for i in range(50)]);ctx=Context.freeze(ds,44,'short');calls=[]
        def measured(bars,side,parent,at):
            calls.append((len(bars),at,side));return dict(span=list(parent),head=2,peak=5,low=8,facts=dict.fromkeys(FIELDS,0.))
        structure=dict(main=[0,40],rear=None)
        with patch('scripts.v3_benchmark.modular_v5.lk_input_producer.runtime.select_structure',return_value=structure):
            r=LKInputProducer(SimpleNamespace(measure=measured)).produce(ctx,None)
        self.assertEqual(calls,[(45,44,'short')]);self.assertEqual(r.status,'measured');self.assertEqual(len(r.facts['vector']),14);self.assertEqual(r.facts['observation']['span'],[0,40])
