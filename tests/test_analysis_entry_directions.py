"""Direction contracts use synthetic bars and never fetch or replay production GT."""
import unittest
from unittest.mock import patch

import core
from core.analyzer.scorer import run_full_analysis
from scripts import batch_analyze, batch_charts, batch_compare
from tests.test_momentum_direction import sample
from core.types import (ScoreCard, GradeScore, ContourResult, ReleaseResult,
                        ReleaseLevel)


class AnalysisEntryDirectionTests(unittest.TestCase):
    def test_invalid_direction_rejected_before_public_data_fetch(self):
        for direction in (None, 'unknown', 'bearish'):
            with self.subTest(direction=direction), patch('core.fetch_kline') as fetch:
                with self.assertRaises(ValueError):
                    core.analyze('TEST', direction=direction)
                fetch.assert_not_called()

    def test_public_api_passes_declared_long_with_market(self):
        frame, *_ = sample()
        with patch('core.fetch_kline', return_value=frame), \
             patch('core.detect_market', return_value='us'), \
             patch('core.get_stock_name', return_value='Synthetic'), \
             patch('core.run_full_analysis', return_value=ScoreCard()) as analyze:
            core.analyze('TEST', direction='long')
        self.assertEqual(analyze.call_args.kwargs['direction'], 'long')
        self.assertEqual(analyze.call_args.kwargs['market'], 'us')

    def test_full_pipeline_rejects_unresolved_side_before_reading_bars(self):
        for direction in (None, 'unknown'):
            with self.subTest(direction=direction), patch('core.analyzer.scorer.analyze_structure') as dl:
                with self.assertRaises(ValueError):
                    run_full_analysis(None, market='us', direction=direction)
                dl.assert_not_called()

    def test_default_us_pipeline_cannot_adopt_downward_break(self):
        frame, dl, pt, ty = sample()
        with patch('core.analyzer.scorer.analyze_structure', return_value=dl), \
             patch('core.analyzer.scorer.analyze_platform', return_value=pt), \
             patch('core.analyzer.scorer.analyze_contour', return_value=ContourResult(score=GradeScore.A, passed=True)), \
             patch('core.analyzer.scorer.analyze_release', return_value=ReleaseResult(score=ReleaseLevel.FIRST, passed=True)), \
             patch('core.analyzer.scorer.analyze_squeeze', return_value=ty):
            card = run_full_analysis(frame, market='us')
        self.assertTrue(card.dn_result.pending)
        self.assertNotEqual(card.dn_result.direction, 'bearish')
        self.assertNotIn(card.position_size, ('1R', '0.5R'))
        self.assertEqual(card.analysis_direction, 'long')

    def test_all_batch_entries_reject_unsupported_side_before_fetch(self):
        entries = ((batch_analyze, lambda d: batch_analyze.main(direction=d)),
                   (batch_charts, lambda d: batch_charts.main(direction=d)),
                   (batch_compare, lambda d: batch_compare.run_one('TEST', '2026-01-01', direction=d)),
                   (batch_compare, lambda d: batch_compare.main(direction=d)))
        for module, call in entries:
            for direction in (None, 'unknown', 'bearish'):
                with self.subTest(entry=module.__name__, direction=direction), patch.object(module, 'fetch_kline', create=True) as fetch:
                    with self.assertRaises(ValueError):
                        call(direction)
                    fetch.assert_not_called()

    def test_batch_compare_passes_long_and_detected_market(self):
        frame, *_ = sample()
        with patch.object(batch_compare, 'fetch_kline', return_value=frame), \
             patch.object(batch_compare, 'detect_market', return_value='us'), \
             patch.object(batch_compare, 'run_full_analysis', return_value=ScoreCard()) as analyze:
            batch_compare.run_one('TEST', '2026-01-01', direction='long')
        self.assertEqual(analyze.call_args.kwargs['direction'], 'long')
        self.assertEqual(analyze.call_args.kwargs['market'], 'us')

    def test_unbound_csv_batch_paths_stop_before_fetch_or_rescore(self):
        for module in (batch_compare, batch_charts):
            with self.subTest(entry=module.__name__), \
                 patch('core.fetch_kline', side_effect=AssertionError('must not fetch')), \
                 patch('core.run_full_analysis', side_effect=AssertionError('must not re-score')):
                with self.assertRaisesRegex(ValueError, 'CSV'):
                    module.main()

    def test_generic_compare_keeps_pending_momentum_unknown(self):
        from core.types import MomentumResult
        frame, *_ = sample()
        with patch.object(batch_compare, 'fetch_kline', return_value=frame), \
             patch.object(batch_compare, 'detect_market', return_value='us'), \
             patch.object(batch_compare, 'run_full_analysis', return_value=ScoreCard(dn_result=MomentumResult(pending=True))):
            result = batch_compare.run_one('TEST', '2026-01-01')
        self.assertEqual(result['DN'], '待定')

    def test_full_pipeline_rejects_contradictory_momentum_result(self):
        frame, dl, pt, ty = sample()
        from core.types import MomentumResult
        inconsistent = MomentumResult(passed=True, pending=False, direction='bearish')
        with patch('core.analyzer.scorer.analyze_structure', return_value=dl), \
             patch('core.analyzer.scorer.analyze_platform', return_value=pt), \
             patch('core.analyzer.scorer.analyze_contour', return_value=ContourResult(score=GradeScore.A, passed=True)), \
             patch('core.analyzer.scorer.analyze_release', return_value=ReleaseResult(score=ReleaseLevel.FIRST, passed=True)), \
             patch('core.analyzer.scorer.analyze_squeeze', return_value=ty), \
             patch('core.analyzer.scorer.analyze_momentum', return_value=inconsistent):
            with self.assertRaisesRegex(ValueError, '方向'):
                run_full_analysis(frame, market='us', direction='long')

    def test_final_long_resistance_veto_is_still_enforced(self):
        frame, dl, pt, ty = sample('bullish')
        from core.types import MomentumResult
        def final_momentum(*args, **kwargs):
            pt.resistance_score = GradeScore.C
            return MomentumResult(score=GradeScore.S, passed=True, pending=False,
                                  direction='bullish', trigger_idx=13)
        with patch('core.analyzer.scorer.analyze_structure', return_value=dl), \
             patch('core.analyzer.scorer.analyze_platform', return_value=pt), \
             patch('core.analyzer.scorer.analyze_contour', return_value=ContourResult(score=GradeScore.A, passed=True)), \
             patch('core.analyzer.scorer.analyze_release', return_value=ReleaseResult(score=ReleaseLevel.FIRST, passed=True)), \
             patch('core.analyzer.scorer.analyze_squeeze', return_value=ty), \
             patch('core.analyzer.scorer.analyze_momentum', side_effect=final_momentum):
            card = run_full_analysis(frame, market='us')
        self.assertEqual(card.pt_result.platform_type, 'resistance')
        self.assertEqual(card.pt_result.score, GradeScore.C)
        self.assertEqual(card.position_size, '不做')

    def test_shared_result_cannot_turn_short_or_unknown_into_long_alert(self):
        from core.decision import decision_for_result
        from web.services.analysis_contract import AnalysisResult
        grades = dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),
                          ('S','A','S','1st','A','S')))
        raw = dict(score_card={}, grades=grades, position_size='1R', market='us',
                   last_price=10., last_data_time='2026-10-02 15:30:00')
        for direction in ('short', None, 'unknown'):
            with self.subTest(direction=direction):
                decision = decision_for_result({**raw, 'direction':direction})
                self.assertEqual(decision['analysis']['recommendation'], '等待')
                self.assertFalse(decision['alert']['eligible'])
                self.assertFalse(any(decision['alert']['eligibility'].values()))
        result = AnalysisResult.model_validate({**raw, 'direction':'short'})
        self.assertEqual(result.direction, 'short')
        self.assertEqual(result.position_size, '等待')
        self.assertFalse(result.decision['alert']['eligible'])
        self.assertEqual(result.score_card['position_size'], '等待')

    def test_fresh_score_card_direction_conflict_and_reverse_momentum_block(self):
        from core.decision import decision_for_result
        grades = dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),
                          ('S','A','S','1st','A','S')))
        for card in ({'analysis_direction':'short'},
                     {'dn_result':{'direction':'bearish','pending':False}}):
            result = decision_for_result(dict(score_card=card, grades=grades,
                                             position_size='1R', direction='long'))
            self.assertEqual(result['analysis']['recommendation'], '等待')
            self.assertFalse(result['alert']['eligible'])
        historical = decision_for_result(dict(score_card={}, grades=grades,
                                              position_size='1R', direction='short'), historical=True)
        self.assertEqual(historical['analysis']['recommendation'], '1R')
        self.assertFalse(historical['alert']['eligible'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
