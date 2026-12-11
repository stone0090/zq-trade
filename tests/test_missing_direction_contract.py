"""Missing result direction must never become a long opportunity or notification."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pydantic import ValidationError
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_workflow_fixes import WorkflowFixture
from core.decision import decision_for_result
from web import config
from web.database import get_db
from web.services.analysis_contract import AnalysisResult, DIMENSIONS


def result():
    from entry_timing_fixture import current_entry_card
    return dict(score_card=current_entry_card(), grades=dict(zip(DIMENSIONS, ['S','A','A','1st','A','A'])),
                position_size='1R', market='us', last_price=10.,
                last_data_time='2026-10-02 15:30:00', schema_version=1, engine='rules')


class MissingDirectionTests(unittest.TestCase):
    def test_absent_direction_does_not_qualify_long(self):
        raw=result(); before=copy.deepcopy(raw)
        decision=decision_for_result(raw)
        self.assertEqual(decision['alert']['classification'], 'none')
        self.assertFalse(any(decision['alert']['eligibility'].values()))
        self.assertEqual(decision['analysis']['recommendation'], '等待')
        self.assertEqual(raw, before)

    def test_contract_rejects_result_without_declared_side(self):
        with self.assertRaises(ValidationError):
            AnalysisResult.model_validate(result())

    def test_explicit_unknown_and_conflicting_declarations_stay_unknown(self):
        from core.decision import resolve_analysis_direction
        variants=[{'direction':None}, {'direction':''}, {'direction':'auto'},
                  {'direction':'unknown'}, {'direction':False},
                  {'direction':'long','score_card':{'analysis_direction':'short'}},
                  {'direction':'long','score_card':{'analysis_metadata':{'direction':'short'}}},
                  {'score_card':{'analysis_direction':'long','analysis_metadata':{'direction':'short'}}},
                  {'direction':None,'score_card':{'analysis_direction':'long'}}]
        for variant in variants:
            with self.subTest(variant=variant):
                raw={**result(),**variant}
                self.assertEqual(resolve_analysis_direction(raw), 'unknown')
                decision=decision_for_result(raw)
                self.assertFalse(any(decision['alert']['eligibility'].values()))
                with self.assertRaises(ValidationError):
                    AnalysisResult.model_validate(raw)

    def test_declared_card_or_metadata_side_is_preserved_without_guessing(self):
        from core.decision import resolve_analysis_direction
        for side in ('long','short'):
            for card in ({'analysis_direction':side}, {'analysis_metadata':{'direction':side}}):
                with self.subTest(side=side, card=card):
                    raw=result();raw['score_card']={**raw['score_card'],**card}
                    self.assertEqual(resolve_analysis_direction(raw), side)
                    typed=AnalysisResult.model_validate(raw)
                    self.assertEqual(typed.direction, side)
                    self.assertEqual(typed.score_card['analysis_direction'], side)
                    self.assertEqual(typed.decision['alert']['eligible'], side=='long')
        legacy_card={'analysis_direction':None}
        self.assertEqual(resolve_analysis_direction({**result(),'direction':'long','score_card':legacy_card}), 'long')

    def test_historical_recommendation_remains_but_alert_is_not_requalified(self):
        raw=result(); before=copy.deepcopy(raw)
        decision=decision_for_result(raw, historical=True)
        self.assertEqual(decision['analysis']['recommendation'], '1R')
        self.assertFalse(decision['alert']['eligible'])
        self.assertEqual(raw,before)

    def test_condition_display_marks_missing_direction_unknown(self):
        from web.services.scan_conditions import assessment
        raw=result()
        value=assessment(raw,'entry_review','result1','task1')
        self.assertEqual(value['direction'],'unknown')
        self.assertIn('direction',value['unknown_items'])
        self.assertNotEqual(value['state'],'CONDITIONS_MET')

    def test_joint_condition_state_cannot_hide_missing_direction(self):
        from web.services.scan_conditions import assessment
        raw=result()
        raw['score_card']['joint_judgement']={'decision':'CONDITIONS_MET',
            'input_binding':{'task_id':'task1','evaluation_stage':'entry_review'},'unknown':[],'negative':[]}
        value=assessment(raw,'entry_review','result1','task1')
        self.assertEqual(value['state'],'UNKNOWN')
        self.assertIn('direction',value['unknown_items'])

    def test_plan_cannot_supply_its_own_long_when_source_direction_is_absent(self):
        from web.services.plan_research import entry_issues
        origin={'decision':{'alert':{'eligible':True},'grades':{}},'current_entry_eligible':True}
        plan={'direction':'long'}
        with patch('web.services.plan_research.risk_reference',return_value={'quantity':1}):
            issues=entry_issues(plan,origin)
        self.assertTrue(any('方向' in issue for issue in issues))


class MissingDirectionPersistenceTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp()
        with get_db() as conn:
            conn.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")

    def test_recording_boundary_rejects_ambiguous_side_before_clock_or_writes(self):
        from web.services.opportunities import record_result
        for variant in ({},{'direction':None}, {'direction':'long','score_card':{'analysis_direction':'short'}}):
            with self.subTest(variant=variant), get_db() as conn:
                with patch('web.services.market_clock.validate_analysis_time') as clock:
                    with self.assertRaisesRegex(ValueError,'方向'):
                        record_result(conn,{'id':'task1','stock_id':'s'}, {**result(),**variant},config.CHARTS_DIR)
                    clock.assert_not_called()
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM scan_results').fetchone()[0],0)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM opportunities').fetchone()[0],0)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)

    def test_task_reports_missing_direction_without_saving_a_long_result(self):
        from web.services.analysis_tasks import AnalysisTaskManager
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,
                                    analyze=lambda *args:result())
        try:
            with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
                batch=manager.submit(['s'],purpose='scan',start_worker=False)
                manager.run_task(batch['task_ids'][0])
            self.assertEqual(manager.history()[0]['state'],'failed')
            stock=self.stock()
            self.assertEqual(stock['status'],'error')
            self.assertIn('方向',stock['error_message'])
            self.assertIsNone(stock['score_card_json'])
            with get_db() as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM scan_results').fetchone()[0],0)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM opportunities').fetchone()[0],0)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)
        finally:manager.shutdown()

    def test_release_review_missing_legacy_direction_is_a_clear_conflict(self):
        from fastapi import HTTPException
        from types import SimpleNamespace
        from test_release_evidence import result as release_result
        from web.services.release_reviews import save
        raw=release_result()
        raw['score_card'].pop('analysis_direction', None)
        with get_db() as conn:
            conn.execute("UPDATE stocks SET score_card_json=?,sf_grade='2nd' WHERE id='s'",(json.dumps(raw['score_card']),))
        with get_db() as conn:
            with self.assertRaises(HTTPException) as raised:
                save(conn,'s',SimpleNamespace())
            self.assertEqual(raised.exception.status_code,409)
            self.assertIn('方向',raised.exception.detail)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM release_reviews').fetchone()[0],0)

    def test_legacy_queued_result_without_direction_cannot_reach_notifier(self):
        from web.services.opportunities import record_result
        from web.services.alert_delivery import deliver_due
        config.CHARTS_DIR.mkdir(exist_ok=True)
        png=config.CHARTS_DIR/'fixture.png';png.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        raw={**result(),'direction':'long','chart_path':str(png)}
        with patch('web.services.market_clock.validate_analysis_time',return_value='live'), get_db() as conn:
            record_result(conn,{'id':'task1','stock_id':'s'},raw,config.CHARTS_DIR)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],1)
            legacy=json.loads(conn.execute('SELECT result_json FROM scan_results').fetchone()[0])
            legacy.pop('direction')
            conn.execute('UPDATE scan_results SET result_json=?',(json.dumps(legacy),))
        notifier=Mock()
        with patch('web.services.opportunities.mark_stale_opportunities'), \
             patch('web.services.alert_delivery.get_notifier',return_value=notifier):
            self.assertEqual(deliver_due(),0)
        notifier.send_card.assert_not_called()
        with get_db() as conn:
            row=conn.execute('SELECT state,last_error FROM notification_outbox').fetchone()
            self.assertEqual(row['state'],'blocked')
            self.assertIn('方向',row['last_error'])


if __name__=='__main__':unittest.main(verbosity=2)
