"""PT/TY/DN chronology is observable; adjustment validity is separate evidence."""
import copy
import unittest
from dataclasses import asdict
from unittest.mock import patch

from core.analyzer.scorer import _check_last_test_adjustment
from core.gt_platform_evidence import group_retests
from core.teacher_v3_platform import group_retests as sealed_group_retests
from core.types import (
    AnalyzerConfig, GradeScore, MomentumResult, PlatformResult, ScoreCard,
    SqueezeResult, StructureResult,
)


class PlatformEventChronologyTests(unittest.TestCase):
    def test_same_candle_retest_separates_only_with_opening_proof(self):
        contacts = [(0, 0), (4, 4)]
        bars = [{'Open': 14.5, 'Close': 14.5} for _ in range(6)]
        bars[2]['Close'] = 13.90
        with patch('core.gt_platform_evidence.confirmed_swings',
                   return_value=([(2, 'low', 4)], [0.165] * 6)):
            for opening, count in ((14.22, 1), (14.23, 2), (14.43, 1)):
                with self.subTest(opening=opening):
                    bars[4]['Open'] = opening
                    with patch('core.teacher_v3_platform.confirmed_swings',
                               return_value=([(2, 'low', 4)], [0.165] * 6)):
                        legacy, _ = sealed_group_retests(bars, contacts, 5, 'long')
                    groups, witnesses = group_retests(bars, contacts, 5, 'long', band=(14.43, 14.495))
                    self.assertEqual(legacy, [contacts])
                    self.assertEqual(len(groups), count)
                    self.assertEqual(len(witnesses), count - 1)
                    if witnesses:
                        self.assertTrue(witnesses[0]['opening_evidence']['confirmed_at_open'])

    def test_same_candle_retest_opening_proof_mirrors_for_support(self):
        contacts = [(0, 0), (4, 4)]
        bars = [{'Open': 14.5, 'Close': 14.5} for _ in range(6)]
        bars[2]['Close'] = 15.10
        bars[4]['Open'] = 14.77
        with patch('core.gt_platform_evidence.confirmed_swings',
                   return_value=([(2, 'high', 4)], [0.165] * 6)):
            groups, proof = group_retests(bars, contacts, 5, 'short', band=(14.505, 14.57))
        self.assertEqual(groups, [[contacts[0]], [contacts[1]]])
        self.assertTrue(proof[0]['opening_evidence']['confirmed_at_open'])

    def card(self, *, touch=464, ty=(452, 464), trigger=465):
        start = 307
        return ScoreCard(
            total_klines=500,
            dl_result=StructureResult(passed=True, score=GradeScore.S,
                                     kline_count=193, structure_start_idx=start,
                                     structure_end_idx=499),
            pt_result=PlatformResult(passed=True, score=GradeScore.S,
                                     platform_type='resistance',
                                     touch_points=[(18, 12.3, 'resistance'),
                                                   (touch-start, 12.3, 'resistance')]),
            ty_result=(SqueezeResult(pending=False, passed=True, score=GradeScore.B,
                                     squeeze_start_idx=ty[0], squeeze_end_idx=ty[1],
                                     squeeze_length=ty[1]-ty[0]+1)
                       if ty is not None else SqueezeResult()),
            dn_result=MomentumResult(pending=trigger is None,
                                     trigger_idx=trigger if trigger is not None else -1),
            position_size='等待', position_reason='释放证据待核',
        )

    def check(self, card):
        before = asdict(copy.deepcopy(card))
        _check_last_test_adjustment(card, AnalyzerConfig())
        after = asdict(card)
        for value in (before, after):
            value['pt_result'].pop('last_test_adjustment')
            value['pt_result'].pop('reasoning')
        self.assertEqual(before, after)  # Facts/explanation cannot change grades or permission.
        result = card.pt_result.last_test_adjustment
        if result:
            self.assertIsNone(result['adjustment_verified'])
            self.assertFalse(result['grades_affected'])
            self.assertFalse(result['reference_threshold_is_teacher_rule'])
            for name in ('bars_to_ty_start', 'bars_to_dn'):
                self.assertTrue(result[name] is None or result[name] >= 0)
        self.assertNotIn('缺乏充分调整', ';'.join(card.pt_result.reasoning))
        return result, ';'.join(card.pt_result.reasoning)

    def test_real_JBS_overlap_is_not_negative_adjustment(self):
        result, text = self.check(self.card())
        self.assertEqual(result['last_test_idx'], 464)
        self.assertEqual(result['ty_relation'], 'overlaps_last_test')
        self.assertIsNone(result['bars_to_ty_start'])
        self.assertEqual(result['bars_to_dn'], 1)
        self.assertIn('区间重叠', text)
        self.assertNotIn('间隔-12', text)

    def test_TY_start_on_test_is_overlap_not_separate_adjustment(self):
        result, _ = self.check(self.card(ty=(464, 470), trigger=471))
        self.assertEqual(result['ty_relation'], 'overlaps_last_test')
        self.assertIsNone(result['bars_to_ty_start'])
        self.assertFalse(result['event_order_conflict'])

    def test_earlier_TY_cannot_prove_later_adjustment(self):
        result, text = self.check(self.card(ty=(445, 450)))
        self.assertEqual(result['ty_relation'], 'before_last_test')
        self.assertIsNone(result['bars_to_ty_start'])
        self.assertIn('不能作为测试后的调整证据', text)

    def test_positive_short_gap_is_reference_not_rejection(self):
        result, text = self.check(self.card(ty=(469, 472), trigger=473))
        self.assertEqual(result['ty_relation'], 'after_last_test')
        self.assertEqual(result['bars_to_ty_start'], 5)
        self.assertIn('仅间隔5根K线', text)
        self.assertIn('不作为评级或开仓条件', text)

    def test_long_gap_does_not_prove_adjustment_passed(self):
        result, text = self.check(self.card(ty=(480, 485), trigger=486))
        self.assertEqual(result['bars_to_ty_start'], 16)
        self.assertIsNone(result['adjustment_verified'])
        self.assertEqual(text, '')

    def test_stale_or_simultaneous_DN_is_not_a_post_test_event(self):
        for trigger, relation, distance in ((460, 'before_last_test', None),
                                             (464, 'same_bar', 0)):
            with self.subTest(trigger=trigger):
                result, text = self.check(self.card(ty=None, trigger=trigger))
                self.assertEqual(result['dn_relation'], relation)
                self.assertEqual(result['bars_to_dn'], distance)
                self.assertIn('未在最后一次测试', text)

    def test_DN_before_TY_end_is_explicit_conflict(self):
        result, text = self.check(self.card(ty=(466, 475), trigger=470))
        self.assertTrue(result['event_order_conflict'])
        self.assertIn('不能按TY完成后启动解释', text)

    def test_pending_intervals_and_missing_tests_do_not_supply_evidence(self):
        card = self.card()
        card.ty_result.pending = True
        card.dn_result.pending = True
        result, _ = self.check(card)
        self.assertEqual(result['ty_relation'], 'unavailable')
        self.assertEqual(result['dn_relation'], 'unavailable')
        self.assertIsNone(result['ty_start_idx'])
        card.pt_result.touch_points = []
        card.pt_result.last_test_adjustment = {}
        result, _ = self.check(card)
        self.assertEqual(result, {})

    def test_latest_test_uses_global_position_not_list_order(self):
        card = self.card()
        card.pt_result.touch_points.reverse()
        result, _ = self.check(card)
        self.assertEqual(result['last_test_idx'], 464)


if __name__ == '__main__':
    unittest.main()
