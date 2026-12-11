"""Independent observations never waive a failed or unresolved entry condition."""
import copy
from contextlib import ExitStack
import unittest
from unittest.mock import patch

import pandas as pd

from core.analyzer import scorer
from core.analyzer.contour import analyze_contour
from core.decision import decision_for_result
from core.serializer import scorecard_to_dict, extract_grades
from core.types import (AnalyzerConfig, StructureResult, PlatformResult, ContourResult,
                        ReleaseResult, SqueezeResult, MomentumResult, GradeScore,
                        ReleaseLevel)
from tests.test_momentum_observed_attempt import fixture


class ComponentIndependenceTests(unittest.TestCase):
    def complete_fixture(self):
        df = pd.DataFrame(dict(Open=10., High=10.2, Low=9.8, Close=10., Volume=100.),
                          index=pd.date_range('2026-01-01', periods=121, freq='h'))
        values = dict(
            analyze_structure=StructureResult(score=GradeScore.S, passed=True,
                kline_count=120, structure_start_idx=0, structure_end_idx=119,
                range_high=10.2, range_low=9.8),
            analyze_platform=PlatformResult(score=GradeScore.A, resistance_score=GradeScore.A,
                resistance_price=10.2),
            analyze_contour=ContourResult(score=GradeScore.A, passed=True),
            analyze_squeeze=SqueezeResult(score=GradeScore.A, passed=True, pending=False),
            analyze_momentum=MomentumResult(score=GradeScore.S, passed=True, pending=False,
                direction='bullish'),
            analyze_release=ReleaseResult(score=ReleaseLevel.FIRST, passed=True))
        return df, values

    def run_components(self, values, df):
        with ExitStack() as stack:
            mocks = {name: stack.enter_context(patch.object(scorer, name, return_value=value))
                     for name, value in values.items()}
            card = scorer.run_full_analysis(df, direction='long', market='us')
        return card, mocks

    def decision(self, card):
        raw = scorecard_to_dict(card)
        return decision_for_result(dict(direction='long', score_card=raw,
            grades=extract_grades(raw), position_size=card.position_size))

    def test_failed_PT_does_not_skip_other_components_or_grant_entry(self):
        df, values = self.complete_fixture()
        values['analyze_platform'].resistance_score = GradeScore.C
        card, mocks = self.run_components(values, df)
        for component in ('analyze_contour', 'analyze_squeeze', 'analyze_momentum', 'analyze_release'):
            mocks[component].assert_called_once()
        self.assertEqual(card.position_size, '不做')
        self.assertIn('PT=C', card.position_reason)
        decision = self.decision(card)
        self.assertFalse(any(decision['alert']['eligibility'].values()))
        self.assertEqual(card.dn_result.score, GradeScore.S)
        self.assertEqual(card.component_evaluation_policy, 'independent-available-components-v1')

    def test_failed_or_pending_LK_does_not_invent_missing_downstream_results(self):
        for pending in (False, True):
            df, values = self.complete_fixture()
            values['analyze_contour'] = ContourResult(score=GradeScore.C, pending=pending)
            card, mocks = self.run_components(values, df)
            for component in ('analyze_squeeze', 'analyze_momentum', 'analyze_release'):
                mocks[component].assert_called_once()
            self.assertFalse(card.dn_result.pending)
            self.assertEqual(card.position_size, '等待' if pending else '不做')
            self.assertFalse(self.decision(card)['alert']['eligible'])

    def test_failed_DL_still_has_own_component_observations_but_no_entry(self):
        df, values = self.complete_fixture()
        values['analyze_structure'].score = GradeScore.C
        values['analyze_structure'].passed = False
        values['analyze_structure'].kline_count = 50
        card, mocks = self.run_components(values, df)
        mocks['analyze_contour'].assert_called_once()
        mocks['analyze_momentum'].assert_called_once()
        self.assertEqual(card.position_size, '不做')
        self.assertIn('DL=C', card.position_reason)

    def test_no_structure_does_not_call_unanchored_components(self):
        df, values = self.complete_fixture()
        values['analyze_structure'] = StructureResult()
        card, mocks = self.run_components(values, df)
        for name in values:
            if name != 'analyze_structure': mocks[name].assert_not_called()
        self.assertTrue(card.early_terminated)
        self.assertEqual(card.position_size, '不做')

    def test_weak_observed_DN_is_actually_computed_even_with_failed_PT(self):
        df, dl, pt, ty, config, _ = fixture(
            dict(Open=11., High=11.1, Low=10.99, Close=11.08))
        df.index = pd.date_range('2026-01-01', periods=len(df), freq='h')
        pt.resistance_score = GradeScore.C
        with patch.object(scorer, 'analyze_structure', return_value=dl), \
             patch.object(scorer, 'analyze_platform', return_value=pt), \
             patch.object(scorer, 'analyze_squeeze', return_value=ty):
            card = scorer.run_full_analysis(df, direction='long', market='us', config=config)
        self.assertEqual(card.dn_result.assessment_status, 'observed_insufficient_force')
        self.assertEqual(card.dn_result.score, GradeScore.C)
        self.assertFalse(card.dn_result.pending)
        self.assertEqual(card.position_size, '不做')

    def test_missing_contour_input_is_pending_not_an_evaluated_C(self):
        df, _ = self.complete_fixture()
        for dl in (StructureResult(), StructureResult(kline_count=10,
                    structure_start_idx=0, structure_end_idx=9)):
            result = analyze_contour(df, dl, AnalyzerConfig(lk_rolling_window=20))
            self.assertTrue(result.pending)
            self.assertFalse(result.passed)

    def test_component_calls_keep_one_frame_and_do_not_supply_teacher_answers(self):
        df, values = self.complete_fixture(); before = df.copy(deep=True)
        values['analyze_platform'].resistance_score = GradeScore.C
        card, mocks = self.run_components(values, df)
        dl = card.dl_result
        for name in ('analyze_platform', 'analyze_contour', 'analyze_squeeze',
                     'analyze_momentum', 'analyze_release'):
            used = mocks[name].call_args.args
            self.assertIs(used[1], dl)
            pd.testing.assert_frame_equal(used[0], df)
        pd.testing.assert_frame_equal(before, df)
        self.assertFalse(self.decision(card)['alert']['eligible'])


if __name__ == '__main__':
    unittest.main()
