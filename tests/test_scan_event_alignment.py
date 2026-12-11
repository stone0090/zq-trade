"""Bar identity and gap units are independent from model/teacher correctness."""
import copy
import unittest
from web.services.scan_evidence import event_alignment


class EventAlignmentTests(unittest.TestCase):
    def fixture(self, merged=1):
        public={'bars':[{} for _ in range(12)]}
        answer={'segments':{'squeeze':['b4','b7'],
                            'momentum_confirmation':[f'b{i}' for i in range(8,8+merged)]}}
        diagnostic={'components':{
            'ty_result':dict(squeeze_start_idx=4,squeeze_end_idx=7,squeeze_length=4,
                             pending=False,gap_to_trigger=merged),
            'dn_result':dict(trigger_idx=7+merged,merged_count=merged,pending=False)}}
        return public,answer,diagnostic

    def test_adjacent_single_and_merged_confirmations_have_zero_intervening_bars(self):
        for merged in (1,2,3):
            with self.subTest(merged=merged):
                p,a,d=self.fixture(merged);out=event_alignment(p,a,d)
                self.assertEqual(out['squeeze']['status'],'same_bars')
                self.assertEqual(out['momentum_confirmation']['status'],'same_bars')
                self.assertEqual(out['code_intervening_bars'],0)
                self.assertEqual(out['code_legacy_gap_to_trigger'],merged)
                self.assertFalse(out['used_to_change_grades'])
                self.assertFalse(out['notification_eligible'])

    def test_shifted_four_bars_are_not_the_same_TY(self):
        p,a,d=self.fixture();a['segments']['squeeze']=['b3','b6']
        out=event_alignment(p,a,d)
        self.assertEqual(out['squeeze']['status'],'different_bars')
        self.assertEqual(out['momentum_confirmation']['status'],'same_bars')

    def test_different_confirmation_merge_is_explicit(self):
        p,a,d=self.fixture();a['segments']['momentum_confirmation']=['b7','b8']
        self.assertEqual(event_alignment(p,a,d)['momentum_confirmation']['status'],'different_bars')

    def test_pending_momentum_does_not_invent_confirmation(self):
        p,a,d=self.fixture();d['components']['dn_result']['pending']=True
        out=event_alignment(p,a,d)
        self.assertEqual(out['momentum_confirmation']['status'],'not_observed_by_code')
        self.assertIsNone(out['code_intervening_bars'])

    def test_missing_model_segments_do_not_claim_agreement(self):
        p,a,d=self.fixture();a['segments']=dict(squeeze=None,momentum_confirmation=[])
        out=event_alignment(p,a,d)
        self.assertEqual(out['squeeze']['status'],'not_provided')
        self.assertEqual(out['momentum_confirmation']['status'],'not_provided')

    def test_invalid_computed_spans_are_not_fabricated(self):
        p,a,d=self.fixture();d['components']['ty_result']['squeeze_start_idx']=-1
        d['components']['dn_result']['merged_count']=True
        out=event_alignment(p,a,d)
        self.assertIsNone(out['squeeze']['computed'])
        self.assertIsNone(out['momentum_confirmation']['computed'])

    def test_inputs_are_not_mutated_and_agreement_has_limited_scope(self):
        p,a,d=self.fixture();before=copy.deepcopy([p,a,d])
        out=event_alignment(p,a,d)
        self.assertEqual([p,a,d],before)
        self.assertEqual(out['scope'],'bar_identity_only_not_semantic_verification')
        self.assertFalse(out['used_to_change_joint_decision'])


if __name__=='__main__':unittest.main()
