"""Synthetic engineering evidence only; temporary database, no network or GT."""
import copy
import json
import unittest
from unittest.mock import patch
from test_workflow_fixes import WorkflowFixture
from core.decision import decision_for_result
from web import config
from web.database import get_db
from web.services.analysis_contract import AnalysisResult
from web.services.analysis_tasks import AnalysisTaskManager
from fastapi.testclient import TestClient
from web.app import app
from web.services.opportunities import record_result
from web.services.alert_delivery import deliver_due


def recovered(side='resistance'):
    from entry_timing_fixture import current_entry_card
    return {'score_card': {**current_entry_card(), 'pt_result': {'platform_type': side, 'score': 'A',
            f'{side}_body_penetrations': 1, f'{side}_post_pen_tests': 2},
            'position_reason': '旧规则恢复'},
            'grades':dict(dl_grade='S',pt_grade='A',lk_grade='A',sf_grade='1st',ty_grade='A',dn_grade='A'),
            'position_size':'1R','market':'us','last_price':100,'last_data_time':'2026-10-05 14:30:00',
            'direction':'short' if side=='support' else 'long'}


class PlatformGuardTests(WorkflowFixture, unittest.TestCase):
    def test_consecutive_bars_after_cross_band_gap_count_only_one_retest(self):
        import pandas as pd
        from core.analyzer.platform import _count_post_penetration_tests, _grade_platform
        from core.types import AnalyzerConfig
        rows=[dict(Open=99,Close=99.1,High=99.3,Low=98.8) for _ in range(60)]
        rows[45]=dict(Open=101,Close=101.1,High=101.2,Low=100.9)
        for i in (46,47):rows[i]=dict(Open=99.7,Close=99.9,High=100,Low=99.5)
        count=_count_post_penetration_tests(pd.DataFrame(rows),100,.2,'resistance')
        grade,_=_grade_platform(dict(touch_count=3,shadow_pens=0,body_pens=1,
                                    post_pen_tests=count,avg_interval=20),AnalyzerConfig())
        r=recovered();r['grades']['pt_grade']=grade.name
        r['score_card']['pt_result']['resistance_post_pen_tests']=count
        d=decision_for_result(r)
        self.assertEqual(count,1);self.assertEqual(grade.name,'C')
        self.assertFalse(d['alert']['eligible']);self.assertEqual(d['analysis']['recommendation'],'不做')

    def test_symmetric_active_sides_pending_and_no_verified_bypass(self):
        for side in ('resistance','support'):
            r=recovered(side)
            r['score_card']['platform_review']={'status':'verified'}
            out=AnalysisResult.model_validate(r).model_dump()
            self.assertEqual(out['grades'],r['grades'])
            self.assertEqual(out['score_card']['pt_result'],r['score_card']['pt_result'])
            self.assertEqual(out['position_size'],'等待')
            self.assertEqual(out['decision']['alert']['classification'],
                             'candidate' if side=='resistance' else 'none')
            self.assertFalse(out['decision']['alert']['eligible'])
            self.assertEqual(out['decision']['analysis']['platform_review']['status'],'pending')

    def test_only_active_penetration_and_old_replay_unchanged(self):
        r=recovered();r['score_card']['pt_result']['resistance_body_penetrations']=0
        r['score_card']['pt_result'].update(support_body_penetrations=1,support_post_pen_tests=2)
        self.assertTrue(decision_for_result(r)['alert']['eligible'])
        self.assertEqual(decision_for_result(r)['analysis']['recommendation'],'1R')
        old=recovered();before=copy.deepcopy(old)
        d=decision_for_result(old,historical=True)
        self.assertTrue(d['alert']['eligible']);self.assertEqual(d['analysis']['recommendation'],'1R')
        self.assertEqual(old,before)

    def test_release_guard_coexists(self):
        r=recovered();r['grades']['sf_grade']='2nd'
        d=decision_for_result(r)
        self.assertTrue(d['analysis']['release_review']['required'])
        self.assertTrue(d['analysis']['platform_review']['required'])
        self.assertFalse(d['alert']['eligible'])
        self.assertEqual(d['analysis']['recommendation'],'等待')

    def test_pre_upgrade_outbox_requalified_without_notifier(self):
        from test_scanner import PNG
        config.CHARTS_DIR.mkdir()
        chart=config.CHARTS_DIR/'fixture.png';chart.write_bytes(PNG)
        from entry_timing_fixture import current_entry_card
        r=recovered();r['score_card']=current_entry_card();r['chart_path']=str(chart)
        r=AnalysisResult.model_validate(r).model_dump()
        with get_db() as c:
            c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
            with patch('web.services.market_clock.validate_analysis_time',return_value='live'):
                record_result(c,{'stock_id':'s','id':'synthetic-old-task'},r,config.CHARTS_DIR)
            pending=c.execute('SELECT latest_result_id FROM opportunities').fetchone()[0]
            c.execute('UPDATE scan_results SET result_json=? WHERE id=?',
                      (json.dumps(recovered()),pending))
        with patch('web.services.market_clock.validate_data_time'),patch('web.services.alert_delivery.get_notifier') as notifier:
            self.assertEqual(deliver_due(),0)
            notifier.assert_not_called()
        with get_db() as c:
            row=c.execute('SELECT state,last_error,attempts FROM notification_outbox').fetchone()
            self.assertEqual(row['state'],'blocked');self.assertEqual(row['attempts'],0)
            self.assertIn('平台实体穿越',row['last_error'])

    def test_scan_api_detail_candidate_without_outbox_or_orders(self):
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:recovered())
        try:
            with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled',end_date=NULL WHERE id='s'")
            with patch('web.services.market_clock.validate_analysis_time',return_value='live'):
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
            client=TestClient(app);detail=client.get('/api/stocks/s').json()
            self.assertEqual(detail['decision']['alert']['classification'],'candidate')
            self.assertEqual(detail['decision']['analysis']['recommendation'],'等待')
            self.assertEqual(self.stock()['pt_grade'],'A')
            self.assertEqual(self.stock()['scan_classification'],'candidate')
            with get_db() as c:
                for table in ('notification_outbox','paper_orders','opportunities'):
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
            self.assertEqual(client.get('/stocks/s?from_page=universe').status_code,200)
        finally:manager.shutdown()
