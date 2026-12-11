import unittest
from unittest.mock import patch
from .contracts import Context
from .test_lk_observation import dataset
from . import clock_parent_span as module


class PreCandidateParentSpanTest(unittest.TestCase):
    def test_candidate_and_future_are_not_visible_to_parent_producer(self):
        ds=dataset(range(120));seen=[]
        def produce(snapshot,side):
            seen.append(snapshot['dataset']);self.assertEqual(side,'long')
            return dict(main=[15,90],rear=[70,90])
        with patch.object(module,'select_structure',side_effect=produce):
            ctx=Context.freeze(ds,100,'long');r=module.assess(ctx)
            ds['bars'][100]['Close']=999.;ds['bars'][110]['Close']=9999.
            s=module.assess(Context.freeze(ds,100,'long'))
        self.assertEqual(len(seen[0]['bars']),100);self.assertEqual(seen[0]['cutoff'],seen[0]['bars'][-1]['time'])
        self.assertEqual(r.facts,s.facts);self.assertEqual(r.facts['value'],76.);self.assertEqual(r.status,'measured');self.assertIsNone(r.grade)
    def test_missing_main_is_not_zero_duration_or_DL_failure(self):
        with patch.object(module,'select_structure',return_value=dict(main=None,rear=[80,98])):
            r=module.assess(Context.freeze(dataset(range(120)),100,'short'))
        self.assertEqual(r.status,'missing_evidence');self.assertIsNone(r.facts['main_bars']);self.assertEqual(r.facts['value'],-1.);self.assertIsNone(r.grade)
    def test_expected_bounds_and_empty_prefix_rejected(self):
        ds=dataset(range(120))
        for ctx in [Context.freeze(ds,100,'long',[1,90]),Context.freeze(ds,100,'long',launch=98),Context.freeze(ds,0,'long')]:
            with self.assertRaises(ValueError):module.assess(ctx)
    def test_validated_spans_cannot_reach_candidate(self):
        with patch.object(module,'select_structure',return_value=dict(main=[2,100],rear=None)):
            with self.assertRaisesRegex(ValueError,'pre-candidate'):
                module.assess(Context.freeze(dataset(range(120)),100,'long'))
