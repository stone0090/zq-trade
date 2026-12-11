"""Selected confirmation means the same bars, not the best earlier breakout."""
import copy
from dataclasses import asdict
import unittest
from unittest.mock import patch

import pandas as pd

from core.analyzer.momentum import analyze_momentum, analyze_selected_confirmation
from core.analyzer.scorer import diagnose_confirmation_span
from core.types import GradeScore
from tests.test_momentum_observed_attempt import fixture
from tests import test_scan_evidence_m30 as scan_fixtures
from web.services.scan_evidence import fuse_scan


def two_confirmations():
    df, dl, pt, ty, config, _ = fixture(
        dict(Open=10., High=11.02, Low=9.99, Close=11.))
    df.loc[14] = [11., 11.12, 10.99, 11.08, 500.]
    df.index = pd.date_range('2026-01-01', periods=len(df), freq='h')
    return df, dl, pt, ty, config


class SelectedConfirmationTests(unittest.TestCase):
    def test_selected_weak_last_bar_cannot_be_replaced_by_stronger_earlier_bar(self):
        df, dl, pt, ty, config = two_confirmations()
        normal = analyze_momentum(df, dl, pt, ty, config, direction='bullish')
        self.assertEqual(normal.trigger_idx, 13)
        with patch('core.analyzer.momentum._find_best_breakout',
                   side_effect=AssertionError('must not reselect')):
            selected = analyze_selected_confirmation(df, dl, pt, ty, 14, 14,
                                                      config, direction='bullish')
        self.assertEqual(selected.trigger_idx, 14)
        self.assertEqual(selected.merged_count, 1)
        self.assertEqual(selected.score, GradeScore.C)
        self.assertFalse(selected.pending)
        self.assertAlmostEqual(selected.force_ratio, .4)

    def test_same_selected_window_reuses_existing_grading_when_normal_selects_it(self):
        df, dl, pt, ty, config, _ = fixture(
            dict(Open=10., High=11., Low=9.98, Close=10.9))
        df.index = pd.date_range('2026-01-01', periods=len(df), freq='h')
        normal = analyze_momentum(df, dl, pt, ty, config, direction='bullish')
        selected = analyze_selected_confirmation(df, dl, pt, ty, 13, 13,
                                                  config, direction='bullish')
        self.assertEqual(asdict(normal), asdict(selected))

    def test_two_bar_assumption_is_kept_as_two_bars_not_replaced_by_single(self):
        df, dl, pt, ty, config = two_confirmations()
        config.dn_max_merged = 3
        selected = analyze_selected_confirmation(df, dl, pt, ty, 13, 14,
                                                  config, direction='bullish')
        self.assertEqual((selected.trigger_idx, selected.merged_count), (14, 2))
        self.assertAlmostEqual(selected.trigger_range, 1.08)
        self.assertEqual(selected.score, GradeScore.B)

    def test_TY_overlap_or_invalid_positions_are_rejected_without_mutation(self):
        df, dl, pt, ty, config = two_confirmations(); config.dn_max_merged = 3
        before = copy.deepcopy((dl, pt, ty)); original = df.copy(deep=True)
        for start, end in ((12,14), (True,14), (14.,14), (-1,14), (14,15),
                           (13,13), (11,14), (14,13)):
            with self.subTest(start=start,end=end), self.assertRaises(ValueError):
                analyze_selected_confirmation(df, dl, pt, ty, start, end,
                                               config, direction='bullish')
        self.assertEqual((dl, pt, ty), before)
        pd.testing.assert_frame_equal(df, original)

    def test_three_bar_grade_mapping_gap_is_not_forced_into_C_or_S(self):
        df, dl, pt, ty, config, _ = fixture(
            dict(Open=10.39, High=10.41, Low=10.38, Close=10.4), max_merged=3)
        df.index = pd.date_range('2026-01-01', periods=len(df), freq='h')
        dl.structure_end_idx=10; dl.kline_count=11
        ty.squeeze_start_idx=7; ty.squeeze_end_idx=10; ty.avg_range=.4
        df.iloc[11] = [9.6,10.01,9.59,10.,100.]
        df.iloc[12] = [10.,10.21,9.99,10.2,100.]
        selected = analyze_selected_confirmation(df, dl, pt, ty, 11, 13,
                                                  config, direction='bullish')
        self.assertTrue(selected.pending)
        self.assertEqual(selected.assessment_status, 'merged_grade_unresolved')
        self.assertEqual(selected.merged_count, 3)

    def test_later_prices_do_not_enter_retrospective_selected_prefix(self):
        df, *_ = two_confirmations()
        baseline = diagnose_confirmation_span(df,0,12,14,14,direction='long',market='us')
        later = pd.DataFrame(dict(Open=1000., High=2000., Low=900., Close=1900.,
                                  Volume=100000.),
                             index=pd.date_range(df.index[-1]+pd.Timedelta(hours=1),
                                                 periods=2,freq='h'))
        extended = diagnose_confirmation_span(pd.concat([df,later]),0,12,14,14,
                                               direction='long',market='us')
        for key in ('momentum','platform','squeeze','conditional_momentum_grade'):
            self.assertEqual(baseline[key],extended[key])
        self.assertEqual(extended['later_rows_excluded'],2)
        self.assertFalse(extended['later_prices_used_in_calculation'])
        self.assertTrue(extended['proposal_may_have_seen_later_rows'])
        self.assertFalse(extended['notification_eligible'])
        self.assertIsNone(extended['position_recommendation'])

    def test_structure_from_after_the_selected_event_is_rejected(self):
        df, *_ = two_confirmations()
        with patch('core.analyzer.scorer.analyze_platform',
                   side_effect=AssertionError('future scope must fail first')):
            with self.assertRaises(ValueError):
                diagnose_confirmation_span(df,0,14,13,13,direction='long',market='us')

    def test_unresolved_short_or_opposite_selected_body_is_not_guessed(self):
        df, dl, pt, ty, config = two_confirmations()
        for side in ('short', 'auto', None):
            with self.subTest(side=side), self.assertRaises(ValueError):
                diagnose_confirmation_span(df,0,12,14,14,direction=side,market='us')
        with self.assertRaises(ValueError):
            analyze_selected_confirmation(df,dl,pt,ty,14,14,config,direction='bearish')

    def test_bad_frozen_rows_are_not_cleaned_or_reindexed(self):
        df, *_ = two_confirmations()
        for mutation in ('nan','duplicate'):
            bad=df.copy(deep=True)
            if mutation=='nan':bad.iloc[3,0]=float('nan')
            else:bad.index=pd.DatetimeIndex([bad.index[0]]*len(bad))
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                diagnose_confirmation_span(bad,0,12,14,14,direction='long',market='us')


class SelectedConfirmationFusionTests(unittest.TestCase):
    def bundle(self):
        helper=scan_fixtures.EvidenceTests();helper.setUp()
        self.addCleanup(helper.doCleanups)
        return helper.bundle()

    def test_selected_diagnostic_is_bound_and_does_not_replace_grades_or_joint(self):
        result,public,answer,directory=self.bundle();before=copy.deepcopy(result)
        output=fuse_scan(result,public,answer,directory)
        joint=output['score_card']['joint_judgement']
        diagnostic=joint['structure_diagnostic']['selected_confirmation_diagnostic']
        self.assertEqual(diagnostic['status'],'conditional_confirmation_computed')
        self.assertEqual(diagnostic['proposed_confirmation_bar_ids'],['b91','b92','b93'])
        self.assertEqual(diagnostic['confirmation_end_idx'],93)
        self.assertEqual(diagnostic['later_rows_excluded'],10)
        self.assertEqual(diagnostic['input_sha256'],public['input_sha256'])
        self.assertEqual(output['grades'],before['grades'])
        self.assertEqual(joint['original_grades'],answer['grades'])
        self.assertEqual(joint['decision'],'UNKNOWN')
        self.assertFalse(diagnostic['used_to_replace_rule_grades'])
        self.assertFalse(output['decision']['alert']['eligible'])
        self.assertEqual(result,before)

    def test_missing_confirmation_preserves_unresolved_state(self):
        result,public,answer,directory=self.bundle()
        answer['segments']['momentum_confirmation']=[]
        out=fuse_scan(result,public,answer,directory)
        diag=out['score_card']['joint_judgement']['structure_diagnostic']['selected_confirmation_diagnostic']
        self.assertEqual(diag['reason'],'missing_selected_confirmation')
        self.assertFalse(out['decision']['alert']['eligible'])

    def test_unavailable_selected_scope_does_not_invalidate_other_diagnostics(self):
        result,public,answer,directory=self.bundle()
        answer['segments']['structure']=['b0','b99']
        out=fuse_scan(result,public,answer,directory)
        diag=out['score_card']['joint_judgement']['structure_diagnostic']
        self.assertEqual(diag['status'],'conditional_components_computed')
        self.assertEqual(diag['selected_confirmation_diagnostic']['status'],'not_evaluated')
        self.assertEqual(diag['selected_confirmation_diagnostic']['reason'],
                         'invalid_selected_confirmation_scope')
        self.assertEqual(out['grades'],result['grades'])


if __name__=='__main__':
    unittest.main()
