import unittest
from copy import deepcopy
from unittest.mock import patch
from .contracts import Context
from .price_bound_events import ReactionEventLedger as Old
from .price_bound_events_v2 import ReactionEventLedger,upgrade
from . import test_price_bound_events as fixtures


class ExplicitContactTests(unittest.TestCase):
    def fixture(self):
        ds=fixtures.market();ds['bars'][41].update(Open=10.8,Low=10.7,Close=11.,High=11.2)
        return ds,[fixtures.observation(ds)]

    def test_gap_over_quote_is_directional_reach_without_range_contact(self):
        ds,rows=self.fixture();r=ReactionEventLedger(ds,rows).assess(Context.freeze(ds,41,'long'));v=r.facts['hypotheses'][0]['landmarks']['center']
        self.assertEqual(v['first_directional_reach'],41);self.assertIsNone(v['first_range_contact']);self.assertEqual(v['first_gap_open_beyond'],41);self.assertIsNone(v['first_body_passage']);self.assertEqual(v['body_span'],[41,41]);self.assertTrue(v['within_first3'])

    def test_offline_upgrade_does_not_rerun_old_counter_or_change_body_facts(self):
        ds,rows=self.fixture();ctx=Context.freeze(ds,44,'long');raw=Old(ds,rows).assess(ctx)
        with patch.object(Old,'object_events',side_effect=AssertionError('old counter must not rerun')):r=upgrade(ctx,raw)
        old=raw.facts['hypotheses'][0]['landmarks']['center'];new=r.facts['hypotheses'][0]['landmarks']['center']
        for k in ('bodies','gaps','body_span','body_sum_in_object_units','first_gap_open_beyond','body_passages'):self.assertEqual(old[k],new[k])
        self.assertNotIn('first_touch',new)

    def test_later_actual_contact_cannot_restart_first3(self):
        ds,rows=self.fixture();ds['bars'][44].update(Open=11.8,Low=9.8,Close=20.,High=20.2);rows=[fixtures.observation(ds)];r=ReactionEventLedger(ds,rows).assess(Context.freeze(ds,44,'long'));v=r.facts['hypotheses'][0]['landmarks']['center']
        self.assertEqual(v['first_range_contact'],44);self.assertEqual(v['age_from_first_range_contact'],1);self.assertEqual(v['age_from_first_directional_reach'],4);self.assertEqual(v['body_span'],[41,43]);self.assertTrue(v['expired_first3'])


if __name__=='__main__':unittest.main()
