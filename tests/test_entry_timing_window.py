"""Real momentum selection on synthetic bars; no teacher labels or network."""
import copy
import unittest

import pandas as pd

from core.analyzer.momentum import analyze_momentum
from core.decision import decision_for_result, standard_analysis_position
from core.entry_timing import entry_timing_review
from core.serializer import scorecard_to_dict, extract_grades
from core.types import (AnalyzerConfig, ScoreCard, StructureResult, PlatformResult,
                        SqueezeResult, ContourResult, ReleaseResult,
                        GradeScore, ReleaseLevel)


def fixture(count=115, stronger_later=False):
    frame = pd.DataFrame([dict(Open=10., High=10.1, Low=9.9, Close=10., Volume=100.)
                          for _ in range(count)])
    frame.iloc[110] = [10., 11.05, 9.98, 11., 500.]
    for i in range(111, count):
        frame.iloc[i] = [11., 11.06, 10.99, 11.02, 100.]
    if stronger_later:
        frame.iloc[113] = [11., 12.7, 10.99, 12.6, 600.]
    dl = StructureResult(score=GradeScore.S, passed=True, kline_count=110,
                         structure_start_idx=0, structure_end_idx=109,
                         range_high=10.2, range_low=9.8)
    ty = SqueezeResult(score=GradeScore.A, passed=True, pending=False,
                       squeeze_start_idx=106, squeeze_end_idx=109,
                       squeeze_length=4, avg_range=.2)
    pt = PlatformResult(score=GradeScore.A, passed=True,
                        resistance_score=GradeScore.A, resistance_price=10.2)
    dn = analyze_momentum(frame, dl, pt, ty, AnalyzerConfig(), direction='bullish')
    return ScoreCard(total_klines=count, analysis_direction='long',
        dl_result=dl, pt_result=pt, ty_result=ty, dn_result=dn,
        lk_result=ContourResult(score=GradeScore.A, passed=True),
        sf_result=ReleaseResult(score=ReleaseLevel.FIRST, passed=True))


def result(card):
    serialized = scorecard_to_dict(card)
    return dict(direction='long', engine='rules', score_card=serialized,
                grades=extract_grades(serialized), position_size='1R')


class EntryTimingTests(unittest.TestCase):
    def test_fifth_bar_old_strong_momentum_is_not_a_current_entry(self):
        card = fixture(); before = copy.deepcopy(card)
        self.assertEqual(card.dn_result.score, GradeScore.S)
        self.assertEqual(card.dn_result.trigger_idx, 110)
        self.assertEqual(standard_analysis_position(card)[0], '不做')
        decision = decision_for_result(result(card))
        self.assertFalse(decision['alert']['eligible'])
        self.assertEqual(decision['analysis']['entry_timing_review']['status'], 'expired')
        self.assertEqual(card, before)

    def test_later_stronger_candidate_cannot_reset_the_same_TY_episode(self):
        card = fixture(stronger_later=True)
        self.assertEqual(card.dn_result.trigger_idx, 113)
        timing = entry_timing_review(scorecard_to_dict(card))
        self.assertEqual(timing['selected_confirmation_age_bars'], 2)
        self.assertEqual(timing['minimum_launch_age_bars'], 4)
        self.assertEqual(timing['status'], 'expired')
        self.assertFalse(decision_for_result(result(card))['alert']['eligible'])

    def test_third_bar_bounds_preserve_otherwise_passing_engineering_result(self):
        card = fixture(113)
        timing = entry_timing_review(scorecard_to_dict(card))
        self.assertEqual((timing['minimum_launch_age_bars'], timing['maximum_launch_age_bars']), (3, 3))
        self.assertEqual(timing['status'], 'within_code_episode_bounds')
        self.assertFalse(timing['first_launch_semantically_verified'])
        self.assertEqual(standard_analysis_position(card)[0], '1R')
        self.assertTrue(decision_for_result(result(card))['alert']['eligible'])

    def test_gap_uncertainty_crossing_third_bar_boundary_waits(self):
        card = fixture(114); card.dn_result.trigger_idx = 111
        timing = entry_timing_review(scorecard_to_dict(card))
        self.assertEqual((timing['minimum_launch_age_bars'], timing['maximum_launch_age_bars']), (3, 4))
        self.assertEqual(timing['status'], 'unknown')
        self.assertEqual(standard_analysis_position(card)[0], '等待')
        self.assertFalse(decision_for_result(result(card))['alert']['eligible'])

    def test_merging_three_bars_does_not_rejuvenate_an_old_launch(self):
        card = fixture(); card.dn_result.trigger_idx = 114; card.dn_result.merged_count = 3
        timing = entry_timing_review(scorecard_to_dict(card))
        self.assertEqual(timing['status'], 'expired')
        self.assertEqual(timing['minimum_launch_age_bars'], 4)

    def test_TY_overlap_and_inconsistent_positional_metadata_are_unknown(self):
        base = scorecard_to_dict(fixture(113))
        mutations = [('total_klines', True), ('total_klines', 0)]
        for key, value in mutations:
            card = copy.deepcopy(base); card[key] = value
            self.assertEqual(entry_timing_review(card)['status'], 'unknown')
        for key, value in [('trigger_idx', 999), ('trigger_idx', True),
                           ('trigger_idx', 109), ('merged_count', 0)]:
            card = copy.deepcopy(base); card['dn_result'][key] = value
            self.assertEqual(entry_timing_review(card)['status'], 'unknown')
        card = copy.deepcopy(base); card['ty_result']['squeeze_length'] = 3
        self.assertEqual(entry_timing_review(card)['status'], 'unknown')

    def test_missing_TY_or_pending_trigger_does_not_grant_timeliness(self):
        card = scorecard_to_dict(fixture(113))
        for dim in ('ty_result', 'dn_result'):
            changed = copy.deepcopy(card); changed[dim]['pending'] = True
            self.assertEqual(entry_timing_review(changed)['status'], 'unknown')

    def test_backend_grades_without_event_evidence_do_not_grant_fresh_trade(self):
        raw = result(fixture(113)); raw['score_card'] = {'analysis_direction':'long'}
        before = copy.deepcopy(raw); decision = decision_for_result(raw)
        self.assertFalse(decision['alert']['eligible'])
        self.assertEqual(decision['analysis']['recommendation'], '等待')
        self.assertEqual(raw, before)

    def test_historical_read_preserves_stored_advice_but_cannot_issue_trade(self):
        raw = result(fixture()); before = copy.deepcopy(raw)
        decision = decision_for_result(raw, historical=True)
        self.assertEqual(decision['analysis']['recommendation'], '1R')
        self.assertFalse(decision['alert']['eligible'])
        self.assertEqual(raw, before)

    def test_frozen_cardinality_conflict_and_empty_input_are_unknown(self):
        card = scorecard_to_dict(fixture(113))
        for bars in ([], [{}]*112):
            changed = copy.deepcopy(card)
            changed['input_evidence'] = {'dataset':{'bars':bars}}
            self.assertEqual(entry_timing_review(changed)['status'], 'unknown')

    def test_explicit_required_C_keeps_its_original_veto_and_grades(self):
        card = fixture(113); card.pt_result.score = GradeScore.C
        before = copy.deepcopy(card)
        self.assertEqual(standard_analysis_position(card)[0], '不做')
        self.assertIn('PT=C', standard_analysis_position(card)[1])
        self.assertEqual(card, before)


from test_workflow_fixes import WorkflowFixture


class EntryTimingPersistenceTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        from web.database import get_db
        with get_db() as conn:
            conn.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")

    def raw(self):
        from entry_timing_fixture import current_entry_card
        from web import config
        config.CHARTS_DIR.mkdir(exist_ok=True)
        chart = config.CHARTS_DIR/'timing-fixture.png'
        chart.write_bytes(b'\x89PNG\r\n\x1a\nsynthetic')
        return dict(direction='long', engine='rules', schema_version=1,
                    score_card=current_entry_card(),
                    grades=dict(dl_grade='S',pt_grade='A',lk_grade='A',
                                sf_grade='1st',ty_grade='A',dn_grade='A'),
                    position_size='1R', market='us', last_price=10.,
                    last_data_time='2026-10-02 15:30:00', chart_path=str(chart))

    def test_expired_native_result_never_creates_a_trade_outbox(self):
        from unittest.mock import patch
        from web import config
        from web.database import get_db
        from web.services.opportunities import record_result
        raw = self.raw()
        raw['score_card']['total_klines'] = 105
        raw['score_card']['dn_result']['trigger_idx'] = 104
        raw['decision'] = {'alert':{'classification':'trade','eligible':True}}
        with patch('web.services.market_clock.validate_analysis_time', return_value='live'), get_db() as conn:
            record_result(conn, {'id':'timing1','stock_id':'s'}, raw, config.CHARTS_DIR)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM opportunities WHERE active=1').fetchone()[0], 0)

    def test_preupgrade_pending_alert_rechecks_timing_without_calling_notifier(self):
        import json
        from unittest.mock import Mock, patch
        from web import config
        from web.database import get_db
        from web.services.opportunities import record_result
        from web.services.alert_delivery import deliver_due
        raw = self.raw()
        with patch('web.services.market_clock.validate_analysis_time', return_value='live'), get_db() as conn:
            record_result(conn, {'id':'timing2','stock_id':'s'}, raw, config.CHARTS_DIR)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0], 1)
            old = json.loads(conn.execute('SELECT result_json FROM scan_results').fetchone()[0])
            old['score_card']['total_klines'] = 105
            old['score_card']['dn_result']['trigger_idx'] = 104
            old['decision'] = {'alert':{'classification':'trade','eligible':True}}
            conn.execute('UPDATE scan_results SET result_json=?', (json.dumps(old),))
        notifier = Mock()
        with patch('web.services.opportunities.mark_stale_opportunities'), \
                patch('web.services.alert_delivery.get_notifier', return_value=notifier):
            self.assertEqual(deliver_due(), 0)
        notifier.send_card.assert_not_called()
        with get_db() as conn:
            row = conn.execute('SELECT state,last_error,attempts FROM notification_outbox').fetchone()
            self.assertEqual(row['state'], 'blocked')
            self.assertEqual(row['attempts'], 0)
            self.assertIn('超过三根', row['last_error'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
