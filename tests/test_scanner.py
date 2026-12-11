"""Opportunity pipeline acceptance: isolated DB, no market or notification network calls."""
import base64
import json
import sqlite3
import sys
import threading
import time
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db,init_db
from web.services.analysis_tasks import AnalysisTaskManager,TaskConflict
from web.services.alert_delivery import deliver_due,recover_delivery
from web.services.scanner import submit_scan
from web.services.market_clock import market_open,validate_data_time,validate_analysis_time

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jfl8AAAAASUVORK5CYII=')

class ScannerTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp()
        config.CHARTS_DIR.mkdir()
        self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,limit=2,analyze=self.result)
        with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
        self.clock=patch('web.services.market_clock.validate_data_time');self.clock.start()
        self.open_clock=patch('web.services.market_clock.market_open',return_value=True);self.open_clock.start()
    def tearDown(self):
        self.manager.shutdown();self.clock.stop();self.open_clock.stop();super().tearDown()
    def result(self,*args,kind='trade',key='',refresh_failed=False):
        chart=config.CHARTS_DIR/(str(time.time_ns())+'.png');chart.write_bytes(PNG)
        grades=dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),('S','A','A','1st','A','A')))
        if kind=='candidate':grades['dn_grade']='待定'
        if kind=='none':grades['dl_grade']='C'
        from entry_timing_fixture import current_entry_card
        return {'direction':'long','score_card':current_entry_card(),'grades':grades,'market':'us','last_price':100,'last_data_time':datetime.now(timezone.utc).isoformat(),
                'chart_path':str(chart),'conclusion':"机会 <b>测试</b>",'engine':'rules','schema_version':1,'opportunity_key':key,'refresh_failed':refresh_failed}
    def scan(self,kind='trade',key='',refresh_failed=False):
        self.manager.analyze=lambda *a:self.result(kind=kind,key=key,refresh_failed=refresh_failed)
        batch=self.manager.submit(['s'],purpose='scan',start_worker=False)
        self.manager._queue.get_nowait();self.manager.run_task(batch['task_ids'][0]);self.manager._queue.task_done();return batch
    def query(self,sql,*params):
        with get_db() as c:return [dict(r) for r in c.execute(sql,params)]
    def active(self):return self.query('SELECT * FROM opportunities WHERE active=1')
    def outbox(self):return self.query('SELECT * FROM notification_outbox')
    def test_scan_preserves_user_edited_instrument_name(self):
        from web.routes.scanner import edit_instrument,InstrumentEdit
        edit_instrument('s',InstrumentEdit(name='用户名称',tags=[]))
        self.scan()
        self.assertEqual(self.stock()['symbol_name'],'用户名称')

    def test_closed_scan_completes_with_chart_and_resumes_after_open(self):
        with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
            self.scan()
        self.assertEqual(self.stock()['status'],'completed')
        self.assertEqual(self.stock()['scan_failures'],0)
        self.assertTrue(Path(self.stock()['chart_path']).exists())
        self.assertEqual(self.active()[0]['validity'],'unknown')
        self.assertEqual(self.outbox()[0]['state'],'blocked')
        sink=Mock()
        with patch('web.services.alert_delivery.get_notifier',return_value=sink):deliver_due()
        sink.send_card.assert_not_called()
        self.scan()
        self.assertEqual(len(self.active()),1)
        self.assertEqual(self.active()[0]['validity'],'active')
        self.assertEqual(self.outbox()[0]['state'],'pending')
        self.assertIsNone(self.outbox()[0]['last_error'])

    def test_closed_scan_can_use_verified_latest_session_cache(self):
        with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
            self.scan(refresh_failed=True)
        self.assertEqual(self.stock()['status'],'completed')
        self.assertEqual(self.outbox()[0]['state'],'blocked')

    def test_instrument_annotation_freezes_without_overwriting_gt(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        self.assertEqual(client.post('/api/scanner/instruments/s/annotation').status_code,409)
        self.scan()
        response=client.post('/api/scanner/instruments/s/annotation')
        self.assertEqual(response.status_code,200)
        sid=response.json()['stock_id']
        snapshot=self.query('SELECT * FROM stocks WHERE id=?',sid)[0]
        self.assertNotEqual(snapshot['chart_path'],self.stock()['chart_path'])
        self.assertTrue(Path(snapshot['chart_path']).is_file())
        self.assertEqual(snapshot['source_type'],'universe_snapshot')
        self.assertIsNone(snapshot['monitoring_state'])
        self.assertEqual(self.query('SELECT * FROM labels WHERE stock_id=?',sid),[])
        self.assertEqual(client.put('/api/stocks/'+sid+'/label',json={'reason':'保持原GT'}).status_code,200)
        self.assertFalse(client.post('/api/scanner/instruments/s/annotation').json()['created'])
        self.assertEqual(self.query('SELECT reason FROM labels WHERE stock_id=?',sid)[0]['reason'],'保持原GT')
        with get_db() as conn:conn.execute("UPDATE stocks SET kline_end_time='2026-09-30 14:00:00' WHERE id='s'")
        self.assertNotEqual(client.post('/api/scanner/instruments/s/annotation').json()['stock_id'],sid)
        Path(self.stock()['chart_path']).unlink()
        with get_db() as conn:conn.execute("UPDATE stocks SET kline_end_time='2026-09-30 15:00:00' WHERE id='s'")
        self.assertEqual(client.post('/api/scanner/instruments/s/annotation').status_code,409)
        self.assertEqual(client.post('/api/scanner/instruments/missing/annotation').status_code,404)

    def test_archive_hides_daily_pool_preserves_snapshot_and_can_restore(self):
        from fastapi.testclient import TestClient
        from web.app import app
        c=TestClient(app);self.scan()
        sid=c.post('/api/scanner/instruments/s/annotation').json()['stock_id']
        original=Path(self.stock()['chart_path']).read_bytes()
        self.assertEqual(c.put('/api/scanner/instruments/state',json={'stock_ids':['s'],'state':'archived'}).status_code,200)
        self.assertEqual(c.get('/api/scanner/instruments',params={'state':'current'}).json()['total'],0)
        self.assertEqual(c.get('/api/scanner/instruments',params={'state':'archived'}).json()['total'],1)
        self.assertEqual(Path(self.stock()['chart_path']).read_bytes(),original)
        self.assertTrue(Path(self.query('SELECT chart_path FROM stocks WHERE id=?',sid)[0]['chart_path']).is_file())
        self.assertEqual(c.put('/api/scanner/instruments/state',json={'stock_ids':['s'],'state':'enabled'}).status_code,200)
        self.assertEqual(c.get('/api/scanner/instruments',params={'state':'current'}).json()['total'],1)

    def test_legacy_interval_preserves_horizon_due_dates_and_failures(self):
        from datetime import timedelta
        from web.services.runtime_settings import save
        self.scan()
        original_due=self.stock()['next_scan_at']
        with get_db() as c:save(c,[('scan_interval_minutes','5')])
        row=self.stock()
        self.assertEqual(row['next_scan_at'],original_due)
        with get_db() as c:
            c.execute("UPDATE stocks SET scan_failures=1,next_scan_at='2030-01-01'")
            save(c,[('scan_interval_minutes','120')])
        self.assertEqual(self.stock()['next_scan_at'],'2030-01-01')

    def test_runtime_settings_defaults_validation_and_atomicity(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        values={r['key']:r['value'] for r in client.get('/api/settings').json()}
        self.assertEqual(values['notify_max_attempts'],'5')
        for key,value in [('notify_max_attempts','0'),('notify_retry_base_seconds','nan'),('notify_batch_size','101'),('scan_interval_minutes','4'),('scan_paused','true')]:
            response=client.put('/api/settings',json={'items':[{'key':'scan_interval_minutes','value':'10'},{'key':key,'value':value}]})
            self.assertEqual(response.status_code,400)
        self.assertEqual(self.query("SELECT * FROM settings WHERE key='scan_interval_minutes'"),[])
        response=client.put('/api/settings',json={'items':[{'key':'scan_interval_minutes','value':'10'},{'key':'scan_paused','value':'1'}]})
        self.assertEqual(response.status_code,200)
        self.assertTrue(submit_scan(automatic=True)['paused'])

    def test_runtime_retry_limit_and_backoff_change_without_restart(self):
        from web.services.runtime_settings import save
        self.scan()
        sink=Mock();sink.send_card.return_value=False
        with get_db() as c:save(c,[('notify_max_attempts','1'),('notify_retry_base_seconds','5')])
        with patch('web.services.alert_delivery.get_notifier',return_value=sink):deliver_due()
        row=self.outbox()[0]
        self.assertEqual(row['attempts'],1)
        self.assertAlmostEqual((datetime.fromisoformat(row['next_attempt_at'])-datetime.fromisoformat(row['claimed_at'])).total_seconds(),10,delta=2)
        with get_db() as c:c.execute("UPDATE notification_outbox SET next_attempt_at='2000-01-01'")
        with patch('web.services.alert_delivery.get_notifier',return_value=sink):deliver_due()
        self.assertEqual(sink.send_card.call_count,1)
        with get_db() as c:save(c,[('notify_max_attempts','2')])
        with patch('web.services.alert_delivery.get_notifier',return_value=sink):deliver_due()
        self.assertEqual(sink.send_card.call_count,2)

    def test_runtime_batch_size_and_detail_url_used_on_next_delivery(self):
        from web.services.runtime_settings import save
        self.scan()
        with get_db() as c:
            c.execute("INSERT INTO stocks(id,symbol,market,status,monitoring_state,created_at) VALUES ('s2','TEST2','us','completed','enabled','2026-10-03')")
        batch=self.manager.submit(['s2'],purpose='scan',start_worker=False)
        self.manager._queue.get_nowait();self.manager.run_task(batch['task_ids'][0]);self.manager._queue.task_done()
        with get_db() as c:save(c,[('notify_batch_size','1'),('opportunities_base_url','http://localhost:8888')])
        sink=Mock();sink.send_card.return_value=True
        with patch('web.services.alert_delivery.get_notifier',return_value=sink):self.assertEqual(deliver_due(),1)
        self.assertEqual(sink.send_card.call_count,1)
        self.assertTrue(sink.send_card.call_args.args[1]['详情链接'].startswith('http://localhost:8888/opportunities/'))
        self.assertEqual(sum(r['state']=='pending' for r in self.outbox()),1)

    def test_legacy_scan_config_api_uses_same_hot_update(self):
        from datetime import timedelta
        from fastapi.testclient import TestClient
        from web.app import app
        self.scan()
        original_due=self.stock()['next_scan_at']
        response=TestClient(app).put('/api/scanner/config',json={'interval_minutes':15,'paused':False})
        self.assertEqual(response.status_code,200)
        row=self.stock()
        self.assertEqual(row['next_scan_at'],original_due)

    def test_failed_instrument_filter_and_status_hide_empty_sweeps(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        self.assertEqual(client.get('/api/scanner/instruments?errors=true').json()['total'],0)
        with get_db() as c:
            c.execute("UPDATE stocks SET scan_error='data unavailable' WHERE id='s'")
            c.execute("INSERT INTO scan_runs(id,source,started_at,total,submitted) VALUES ('empty','scheduled','2026-10-03',0,0)")
            c.execute("INSERT INTO scan_runs(id,source,started_at,total,submitted) VALUES ('manual','manual','2026-10-03',0,0)")
        self.assertEqual(client.get('/api/scanner/instruments?errors=true').json()['total'],1)
        with patch('web.services.analysis_tasks.get_task_manager',return_value=self.manager):
            self.assertEqual([r['id'] for r in client.get('/api/scanner/status').json()['runs']],['manual'])

    def test_automatic_checks_without_submission_do_not_accumulate_runs(self):
        with patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.scanner.market_open',return_value=False):
            submit_scan(automatic=True)
        self.assertEqual(self.query('SELECT * FROM scan_runs'),[])
        with get_db() as c:c.execute("UPDATE stocks SET next_scan_at='2099-01-01'")
        with patch('web.services.scanner.get_task_manager',return_value=self.manager):submit_scan(automatic=True)
        self.assertEqual(self.query('SELECT * FROM scan_runs'),[])

    def test_opportunity_to_annotation_preserves_evidence_and_is_idempotent(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app);self.scan();oid=self.active()[0]['id']
        evidence=self.query('SELECT * FROM scan_results WHERE id=?',self.active()[0]['result_id'])[0]
        response=client.post('/api/scanner/opportunities/'+oid+'/annotation')
        self.assertEqual(response.status_code,200);data=response.json();self.assertTrue(data['created'])
        sid=data['stock_id'];stock=self.query('SELECT * FROM stocks WHERE id=?',sid)[0]
        frozen=Path(stock['chart_path']).read_bytes()
        self.assertEqual(frozen,Path(evidence['chart_path']).read_bytes())
        self.assertNotEqual(stock['chart_path'],evidence['chart_path'])
        self.assertIsNone(stock['monitoring_state']);self.assertIsNotNone(stock['end_date'])
        self.assertEqual(self.query('SELECT * FROM labels WHERE stock_id=?',sid),[])
        client.put('/api/stocks/'+sid+'/label',json={'dl_grade':'B','reason':'人工GT，不应覆盖'})
        second=client.post('/api/scanner/opportunities/'+oid+'/annotation').json()
        self.assertFalse(second['created']);self.assertEqual(second['stock_id'],sid)
        self.assertEqual(self.query('SELECT reason FROM labels WHERE stock_id=?',sid)[0]['reason'],'人工GT，不应覆盖')
        self.assertEqual(Path(stock['chart_path']).read_bytes(),frozen)

    def test_same_stock_different_intraday_cutoffs_create_independent_gt(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app);original=self.result
        ids=[]
        for n,value in enumerate(['2026-03-09T14:30:00+00:00','2026-03-09T15:30:00+00:00']):
            with patch.object(self,'result',side_effect=lambda *a,**kw:{**original(*a,**kw),'last_data_time':value}):self.scan(key=str(n))
            oid=self.active()[0]['id']
            ids.append(client.post('/api/scanner/opportunities/'+oid+'/annotation').json()['stock_id'])
        self.assertNotEqual(*ids)
        cutoffs=[r['end_date'] for r in self.query('SELECT end_date FROM stocks WHERE end_date IS NOT NULL ORDER BY end_date')]
        self.assertEqual(cutoffs,['2026-03-09 10:30:00','2026-03-09 11:30:00'])

    def test_annotation_import_and_global_cutoff_sort(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        for cutoff in ['2026-03-09 12:30','2026-03-10','2026-03-09','2026-03-09 10:30']:
            self.assertEqual(client.post('/api/stocks/import',json={'symbols':['REPEAT'],'end_date':cutoff}).status_code,200)
        response=client.get('/api/stocks?page_size=2').json()
        self.assertEqual(response['total'],4)
        self.assertEqual([r['end_date'] for r in response['items']],['2026-03-10','2026-03-09'])
        self.assertEqual([r['end_date'] for r in client.get('/api/stocks?page_size=2&page=2').json()['items']],['2026-03-09 12:30:00','2026-03-09 10:30:00'])
        self.assertEqual(client.post('/api/stocks/import',json={'symbols':['REPEAT'],'end_date':'2026-03-09 12:30'}).json()['skipped'],1)
        self.assertEqual(client.post('/api/stocks/import',json={'symbols':['REPEAT'],'end_date':'2026-03-09 99:00'}).status_code,422)

    def test_opportunity_annotation_without_chart_leaves_no_partial_record(self):
        from fastapi.testclient import TestClient
        from web.app import app
        self.scan();oid=self.active()[0]['id'];rid=self.active()[0]['result_id']
        with get_db() as c:c.execute('UPDATE scan_results SET chart_path=NULL WHERE id=?',(rid,))
        self.assertEqual(TestClient(app).post('/api/scanner/opportunities/'+oid+'/annotation').status_code,409)
        self.assertEqual(self.query('SELECT id FROM stocks WHERE end_date IS NOT NULL'),[])

    def test_direct_trade_without_upgrade_or_paper_order(self):
        self.scan();self.assertEqual(len(self.active()),1)
        self.assertEqual(self.stock()['watch_status'],'idle')
        self.assertEqual(self.query('SELECT * FROM paper_orders'),[])
        self.assertEqual(self.outbox()[0]['state'],'pending')
    def test_result_and_alert_intent_are_atomic(self):
        self.scan();self.assertEqual(len(self.query('SELECT * FROM scan_results')),1)
        self.assertEqual(self.stock()['scan_classification'],'trade')
        self.assertEqual(len(self.outbox()),1)
    def test_same_opportunity_deduplicates_new_bar(self):
        self.scan();oid=self.active()[0]['id'];self.scan()
        self.assertEqual(self.active()[0]['id'],oid);self.assertEqual(len(self.outbox()),1)
        self.assertEqual(len(self.query('SELECT * FROM scan_results')),2)
    def test_invalid_then_reappearing_creates_new_opportunity(self):
        self.scan();self.scan('none');self.assertEqual(self.active(),[])
        self.assertEqual(self.outbox()[0]['state'],'cancelled');self.scan();self.assertEqual(len(self.outbox()),2)
    def test_new_setup_key_replaces_old_opportunity(self):
        self.scan(key='setup1');self.scan(key='setup2');self.assertEqual(len(self.active()),1);self.assertEqual(len(self.outbox()),2)
    def test_candidate_has_no_trade_alert(self):
        self.scan('candidate');self.assertEqual(self.active(),[]);self.assertEqual(self.stock()['scan_classification'],'candidate')
    def test_market_failure_is_not_no_opportunity(self):
        self.scan();self.scan(refresh_failed=True)
        self.assertEqual(self.active()[0]['validity'],'unknown');self.assertEqual(self.stock()['scan_failures'],1)
        self.assertEqual(self.outbox()[0]['state'],'blocked');self.assertEqual(self.stock()['scan_classification'],'trade')
    def test_recovery_keeps_opportunity_and_unblocks_delivery(self):
        self.scan();oid=self.active()[0]['id'];self.scan(refresh_failed=True);self.scan()
        self.assertEqual(self.active()[0]['id'],oid);self.assertEqual(self.active()[0]['validity'],'active');self.assertEqual(self.outbox()[0]['state'],'pending')
    def test_stale_data_cannot_overwrite_or_alert(self):
        old=self.stock()['last_price']
        with patch('web.services.market_clock.validate_data_time',side_effect=ValueError('stale')):self.scan()
        self.assertEqual(self.active(),[]);self.assertEqual(self.stock()['status'],'error');self.assertEqual(self.stock()['last_price'],old)
    def test_missing_chart_cannot_alert(self):
        def missing(*args):r=self.result();r['chart_path']=None;return r
        self.manager.analyze=missing;b=self.manager.submit(['s'],purpose='scan',start_worker=False);self.manager.run_task(b['task_ids'][0])
        self.assertEqual(self.active(),[]);self.assertEqual(self.query('SELECT * FROM scan_results'),[])
    def test_evidence_snapshot_is_immutable(self):
        self.scan();first=self.query('SELECT * FROM scan_results')[0];path=Path(first['chart_path']);self.scan()
        self.assertNotEqual(str(path),self.stock()['chart_path']);self.assertEqual(path.read_bytes(),PNG)
    def test_notify_fail_then_manual_retry_and_success(self):
        self.scan();notifier=Mock();notifier.send_card.side_effect=[False,True]
        with patch('web.services.alert_delivery.get_notifier',return_value=notifier):
            self.assertEqual(deliver_due(),0);self.assertEqual(self.outbox()[0]['state'],'failed')
            with get_db() as c:c.execute("UPDATE notification_outbox SET next_attempt_at='2000-01-01'")
            self.assertEqual(deliver_due(),1);self.assertEqual(self.outbox()[0]['state'],'sent')
            self.scan();self.assertEqual(deliver_due(),0)
        self.assertEqual(notifier.send_card.call_count,2)
        fields=notifier.send_card.call_args.args[1]
        self.assertIn('/opportunities/',fields['详情链接'])
    def test_notification_limit_and_unconfigured_channel(self):
        self.scan()
        with patch('web.services.alert_delivery.get_notifier',return_value=None):deliver_due()
        self.assertEqual(self.outbox()[0]['attempts'],0);self.assertIn('未配置',self.outbox()[0]['last_error'])
        with get_db() as c:c.execute("UPDATE notification_outbox SET attempts=5,next_attempt_at='2000-01-01'")
        with patch('web.services.alert_delivery.get_notifier') as notifier:deliver_due();notifier.assert_not_called()
    def test_expired_alert_is_not_sent(self):
        self.scan();self.scan('none')
        with patch('web.services.alert_delivery.get_notifier') as notifier:deliver_due();notifier.assert_not_called()
    def test_stale_alert_is_blocked_before_delivery(self):
        self.scan()
        with patch('web.services.market_clock.validate_data_time',side_effect=ValueError('stale')):
            with patch('web.services.alert_delivery.get_notifier') as notifier:deliver_due();notifier.assert_not_called()
        self.assertEqual(self.outbox()[0]['state'],'blocked')
    def test_restart_recovers_sending_notification(self):
        self.scan()
        with get_db() as c:c.execute("UPDATE notification_outbox SET state='sending'")
        recover_delivery();self.assertEqual(self.outbox()[0]['state'],'failed')
    def test_automatic_scan_only_due_enabled_open_market(self):
        with patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.scanner.market_open',return_value=False):
            r=submit_scan(automatic=True);self.assertEqual(r['submitted'],0);self.assertEqual(r['skipped'],1)
        with get_db() as c:c.execute("UPDATE stocks SET next_scan_at='2099-01-01'")
        with patch('web.services.scanner.get_task_manager',return_value=self.manager):self.assertEqual(submit_scan(automatic=True)['total'],0)
    def test_automatic_pause_manual_remains_available(self):
        self.setting('scan_paused','1');self.assertTrue(submit_scan(automatic=True)['paused'])
        with patch('web.services.scanner.get_task_manager',return_value=self.manager):self.assertEqual(submit_scan()['submitted'],1)
    def test_same_stock_repeated_submit_is_skipped(self):
        self.manager.submit(['s'],purpose='scan',start_worker=False)
        with patch('web.services.scanner.get_task_manager',return_value=self.manager):self.assertEqual(submit_scan()['skipped'],1)
    def test_migration_preserves_labels_and_positions(self):
        with get_db() as c:
            c.execute("UPDATE stocks SET monitoring_state=NULL,watch_status='holding' WHERE id='s'")
        init_db();self.assertEqual(self.stock()['monitoring_state'],'enabled');self.assertEqual(self.stock()['watch_status'],'holding')
        with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='paused' WHERE id='s'")
        init_db();self.assertEqual(self.stock()['monitoring_state'],'paused')
    def test_pause_cancels_inflight_result_and_expires_alert(self):
        from web.routes.scanner import membership,Membership
        self.scan();entered=threading.Event();release=threading.Event()
        def slow(*args):entered.set();release.wait(2);return self.result()
        self.manager.analyze=slow;self.manager.submit(['s'],purpose='scan');self.assertTrue(entered.wait(1))
        membership(Membership(stock_ids=['s'],state='paused'));release.set()
        deadline=time.monotonic()+2
        while self.manager._queue.unfinished_tasks and time.monotonic()<deadline:time.sleep(.01)
        self.assertEqual(self.active(),[]);self.assertEqual(self.stock()['monitoring_state'],'paused');self.assertEqual(len(self.query('SELECT * FROM scan_results')),1)
        with self.assertRaises(TaskConflict):self.manager.submit(['s'],purpose='scan')
    def test_backup_restore_keeps_opportunity_snapshot(self):
        from scripts.backup import create_backup,restore_backup
        self.scan();manifest=create_backup(Path(self.tmp.name)/'backup');self.assertEqual(len(manifest['charts']),2)
        restored=restore_backup(Path(self.tmp.name)/'backup',Path(self.tmp.name)/'restored')
        with sqlite3.connect(restored) as c:path=c.execute('SELECT chart_path FROM scan_results').fetchone()[0]
        self.assertTrue(Path(path).is_file());self.assertTrue(Path(path).is_relative_to((Path(self.tmp.name)/'restored').resolve()))
    def test_api_membership_validation_review_and_retry(self):
        from fastapi.testclient import TestClient
        from web.app import app
        c=TestClient(app);self.scan();oid=self.active()[0]['id']
        self.assertEqual(c.post('/api/scanner/instruments',json={'symbols':['700','00700','<bad>']}).status_code,422)
        r=c.post('/api/scanner/instruments',json={'symbols':['700','00700']});self.assertEqual(r.json()['added'],1)
        self.assertEqual(c.get('/api/scanner/instruments').json()['total'],2)
        self.assertEqual(c.put('/api/scanner/config',json={'interval_minutes':0}).status_code,422)
        self.assertEqual(c.put('/api/scanner/opportunities/'+oid+'/review',json={'state':'viewed'}).status_code,200)
        self.assertEqual(c.get('/api/scanner/opportunities/'+oid).json()['review_state'],'viewed')
        self.assertEqual(c.post('/api/scanner/opportunities/'+oid+'/retry').status_code,409)
        self.assertEqual(c.get('/api/scanner/opportunities/'+oid+'/chart').content,PNG)
        self.assertNotIn('chart_path',c.get('/api/scanner/opportunities/'+oid).json()['evidence']['result'])
    def test_pause_completed_scan_preserves_last_result_status(self):
        from web.routes.scanner import membership,Membership
        self.scan();membership(Membership(stock_ids=['s'],state='paused'))
        self.assertEqual(self.stock()['status'],'completed')
        self.assertEqual(self.stock()['monitoring_state'],'paused')
        with self.assertRaises(TaskConflict):self.manager.submit(['s'])
    def test_tags_and_state_batch_are_atomic(self):
        from fastapi.testclient import TestClient
        from web.app import app
        c=TestClient(app)
        r=c.put('/api/scanner/instruments/tags',json={'stock_ids':['s'],'tags':["O'Reilly <b>组</b>","O'Reilly <b>组</b>"]})
        self.assertEqual(r.status_code,200)
        self.assertEqual(c.get('/api/scanner/instruments',params={'tag':"O'Reilly <b>组</b>"}).json()['total'],1)
        self.assertEqual(c.put('/api/scanner/instruments/tags',json={'stock_ids':['s','missing'],'tags':['new']}).status_code,404)
        self.assertEqual(c.get('/api/scanner/instruments').json()['items'][0]['tags'],["O'Reilly <b>组</b>"])
        self.assertEqual(c.put('/api/scanner/instruments/state',json={'stock_ids':['s','missing'],'state':'paused'}).status_code,404)
        self.assertEqual(self.stock()['monitoring_state'],'enabled')
    def test_queue_capacity_does_not_lose_due_instruments(self):
        self.manager.submit(['s'],purpose='scan',start_worker=False)
        with get_db() as c:
            c.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,status,created_at) VALUES ('x','OTHER','us','enabled','pending','2026-10-03')")
            c.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,status,created_at) VALUES ('y','THIRD','us','enabled','pending','2026-10-03')")
        original=self.manager.start
        self.manager.start=lambda:None
        try:
            with patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.scanner.market_open',return_value=True):
                report=submit_scan(automatic=True)
            self.assertEqual(report['submitted'],1);self.assertEqual(report['skipped'],2)
            self.assertIsNone(self.query("SELECT next_scan_at FROM stocks WHERE id='y'")[0]['next_scan_at'])
        finally:self.manager.start=original
    def test_delivery_no_global_write_lock_while_sending(self):
        self.scan()
        def send(*args):
            with get_db() as c:c.execute("UPDATE stocks SET symbol_name='notifier concurrent save' WHERE id='s'")
            return True
        notifier=Mock();notifier.send_card=send
        with patch('web.services.alert_delivery.get_notifier',return_value=notifier):self.assertEqual(deliver_due(),1)
        self.assertEqual(self.stock()['symbol_name'],'notifier concurrent save')
    def test_real_scheduler_dispatches_through_shared_queue(self):
        from scheduler import engine
        with get_db() as c:c.execute("UPDATE stocks SET next_scan_at='2000-01-01' WHERE id='s'")
        with patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.scanner.market_open',return_value=True),patch('web.services.opportunity_horizon.scan_window_open',return_value=True),patch('web.services.premarket_schedule.refresh'):
            engine.start_scheduler()
            try:
                engine.get_scheduler().add_job('scheduler.jobs:scan_sweep',id='acceptance-sweep')
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    if self.query("SELECT id FROM analysis_tasks WHERE purpose='scan'"):break
                    time.sleep(.02)
                self.assertEqual(len(self.query("SELECT id FROM analysis_tasks WHERE purpose='scan'")),1)
                self.assertEqual(self.query('SELECT source FROM scan_runs')[0]['source'],'scheduled')
            finally:engine.stop_scheduler()
    def test_exhausted_delivery_remains_manually_retryable_after_recovery(self):
        self.scan()
        with get_db() as c:c.execute("UPDATE notification_outbox SET state='failed',attempts=5")
        self.scan(refresh_failed=True);self.scan()
        self.assertEqual(self.outbox()[0]['state'],'failed')
    def test_sent_opportunity_becomes_unknown_when_data_ages(self):
        from web.services.opportunities import mark_stale_opportunities
        self.scan()
        with get_db() as c:c.execute("UPDATE notification_outbox SET state='sent'")
        with patch('web.services.market_clock.validate_data_time',side_effect=ValueError('stale')):mark_stale_opportunities()
        self.assertEqual(self.active()[0]['validity'],'unknown')
        self.assertEqual(self.outbox()[0]['state'],'sent')
    def test_wrong_market_result_is_rejected(self):
        def wrong(*args):r=self.result();r['market']='cn';return r
        self.manager.analyze=wrong;b=self.manager.submit(['s'],purpose='scan',start_worker=False);self.manager.run_task(b['task_ids'][0])
        self.assertEqual(self.active(),[]);self.assertEqual(self.stock()['market'],'us')
    def test_no_overwrite_original_gt(self):
        with get_db() as c:c.execute("INSERT INTO labels(id,stock_id,dl_grade,created_at,updated_at) VALUES ('gt','s','C','2026-10-03','2026-10-03')")
        self.scan();self.assertEqual(self.query('SELECT dl_grade FROM labels')[0]['dl_grade'],'C')

class MarketClockTests(unittest.TestCase):
    def test_live_provider_filters_non_session_cache_and_falls_back(self):
        import pandas as pd
        from core.data import fetcher
        def data(times):
            return pd.DataFrame({'Open':100.,'High':101.,'Low':99.,'Close':100.,'Volume':100.},index=pd.DatetimeIndex(times))
        regular=data(pd.date_range('2026-10-02 09:30',periods=7,freq='h'))
        malformed=data(pd.date_range('2026-10-02 21:30',periods=7,freq='h'))
        clean=fetcher._regular_session_data(pd.concat([regular,malformed]),'us')
        self.assertEqual(list(clean.index),list(regular.index))
        aware=regular.copy();aware.index=aware.index.tz_localize('America/New_York').tz_convert('UTC')
        self.assertEqual(list(fetcher._regular_session_data(aware,'us').index),list(regular.index))
        with self.assertRaises(ValueError):fetcher._regular_session_data(malformed,'us')
        with patch.object(fetcher,'_check_lib',return_value=False),patch.object(fetcher,'_try_sources',side_effect=lambda sources: self.choose_valid_source(sources)),patch.object(fetcher,'_fetch_via_em_us_hourly',return_value=malformed),patch.object(fetcher,'_fetch_yahoo',return_value=regular),patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
            output=fetcher._fetch_hk_us('AAPL',market='us',live=True)
        self.assertEqual(list(output.index),list(regular.index))

    def choose_valid_source(self,sources):
        with self.assertRaises(ValueError):sources[0][1]()
        return sources[1][0],sources[1][1]()

    def test_closed_analysis_uses_last_exchange_session(self):
        saturday=datetime.fromisoformat('2026-10-03T14:42:00+00:00')
        self.assertEqual(validate_analysis_time('us','2026-10-02 15:30:00',saturday),'closed')
        self.assertEqual(validate_analysis_time('cn','2026-09-30 15:00:00',saturday),'closed')
        for value in ('2026-10-01 15:30:00','2026-10-02 10:30:00','2026-10-05 15:30:00','2026-10-02 23:00:00'):
            with self.assertRaises(ValueError):validate_analysis_time('us',value,saturday)
        with self.assertRaises(ValueError):
            validate_analysis_time('us','2026-10-02 15:30:00',datetime.fromisoformat('2026-10-05T14:00:00+00:00'))
        # Lunch breaks use the morning's last trading minute, not yesterday's close.
        lunch=datetime.fromisoformat('2026-09-30T04:30:00+00:00')
        self.assertEqual(validate_analysis_time('hk','2026-09-30 12:00:00',lunch),'closed')

    def dt(self,value):return datetime.fromisoformat(value)
    def test_cn_holiday_lunch_and_weekend(self):
        self.assertTrue(market_open('cn',self.dt('2026-09-30T02:30:00+00:00')))
        self.assertFalse(market_open('cn',self.dt('2026-09-30T04:00:00+00:00')))
        self.assertFalse(market_open('cn',self.dt('2026-10-01T02:30:00+00:00')))
        self.assertFalse(market_open('cn',self.dt('2026-10-03T02:30:00+00:00')))
    def test_us_dst_and_separate_market_session(self):
        self.assertTrue(market_open('us',self.dt('2026-10-02T14:30:00+00:00')))
        self.assertFalse(market_open('hk',self.dt('2026-10-02T14:30:00+00:00')))
        self.assertFalse(market_open('us',self.dt('2026-01-05T14:00:00+00:00')))
        self.assertTrue(market_open('us',self.dt('2026-01-05T15:00:00+00:00')))
    def test_completed_bar_at_session_close_is_valid(self):
        validate_data_time('us','2026-10-02 16:00:00',self.dt('2026-10-02T20:05:00+00:00'))
        validate_data_time('hk','2026-09-30 12:00:00',self.dt('2026-09-30T04:05:00+00:00'))
    def test_bar_freshness_and_market_timezone(self):
        now=self.dt('2026-10-02T14:30:00+00:00')
        validate_data_time('us','2026-10-02 10:00:00',now)
        for value in ('2026-10-01 15:30:00','2026-10-02 12:00:00','2026-10-02 07:00:00'):
            with self.assertRaises(ValueError):validate_data_time('us',value,now)

if __name__=='__main__':unittest.main(verbosity=2)
