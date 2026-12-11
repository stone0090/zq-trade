import unittest
from unittest.mock import patch
import numpy as np
from . import clock_measured_gate as m
from .contracts import digest


class TestClockMeasuredGate(unittest.TestCase):
    def setUp(self):self.old=np.array([[.2,.8],[.7,.3]]);self.new=np.array([[.6,.4],[.1,.9]])

    def test_missing_new_price_object_uses_original_clock(self):
        r=m.choose(self.old,self.new,[.1,np.nan]);self.assertEqual(r['index'],0);self.assertEqual(r['proposed_index'],1);self.assertFalse(r['apply_augmented'])

    def test_actual_zero_is_observed_and_can_change_clock(self):
        r=m.choose(self.old,self.new,[np.nan,0.]);self.assertEqual(r['index'],1);self.assertTrue(r['apply_augmented'])

    def test_both_missing_do_not_use_refitted_other_features(self):
        r=m.choose(self.old,self.new,[np.nan,np.nan]);self.assertEqual(r['index'],0);self.assertIsNone(r['proposed_fact'])

    def test_genuine_observed_old_and_new_can_switch(self):
        self.assertEqual(m.choose(self.old,self.new,[-.2,.3])['index'],1)

    def test_unaligned_or_infinite_facts_rejected(self):
        with self.assertRaises(ValueError):m.choose(self.old,self.new,[.1])
        with self.assertRaises(ValueError):m.choose(self.old,self.new,[.1,float('inf')])

    def test_nonmarket_fields_cannot_reach_feature_producer(self):
        ds={'expected_clock':1}
        with patch.object(m,'enrich') as call:
            with self.assertRaises(ValueError):m.predict(dict(dataset=ds,sha256=digest(ds)),None,None)
            call.assert_not_called()
