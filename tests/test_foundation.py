"""Network-free regressions for durable tasks, committed projections, and lifecycle."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db,get_connection
from web.services.analysis_tasks import AnalysisTaskManager,TaskConflict,QueueFull,get_task_manager
from web.services.analysis_contract import AnalysisResult,DIMENSIONS


def result(*args):
    return {'direction':'long','score_card':{},'grades':dict(zip(DIMENSIONS,['S','A','B','1st','待定','待定'])),
            'market':'us','last_price':100,'last_data_time':'2026-03-09 15:30:00','symbol_name':'Test'}


def wait_until(predicate):
    deadline=time.monotonic()+3
    while time.monotonic()<deadline:
        if predicate(): return
        time.sleep(0.01)
    raise AssertionError('Task did not reach expected state')


class FoundationTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.managers=[]
        self.old_flags=(config.SCHEDULER_ENABLED,config.IMPORT_LABELED_CASES,config.LOG_DIR)
        config.SCHEDULER_ENABLED=False;config.IMPORT_LABELED_CASES=False;config.LOG_DIR=Path(self.tmp.name)/'logs'
    def tearDown(self):
        for manager in self.managers: manager.shutdown()
        super().tearDown()
        config.SCHEDULER_ENABLED,config.IMPORT_LABELED_CASES,config.LOG_DIR=self.old_flags
    def manager(self,limit=32,analyze=result):
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,limit,analyze=analyze)
        self.managers.append(manager)
        return manager
    def add_stock(self,sid):
        with get_db() as c:c.execute("INSERT INTO stocks(id,symbol,market,status,created_at) VALUES (?,?,'us','pending','2026-10-03')",(sid,sid.upper()))
    def test_queue_capacity_and_duplicate_are_atomic(self):
        m=self.manager(limit=1);m.submit(['s'],start_worker=False)
        with self.assertRaises((QueueFull,TaskConflict)):m.submit(['s'],start_worker=False)
        self.add_stock('other')
        with self.assertRaises(QueueFull):m.submit(['other'],start_worker=False)
        self.assertEqual(len(m.history()),1)
    def test_missing_batch_stock_rolls_back(self):
        m=self.manager()
        with self.assertRaises(LookupError):m.submit(['s','missing'])
        self.assertEqual(m.history(),[]);self.assertIsNone(self.stock()['analysis_task_id'])
    def test_results_and_history_persist(self):
        m=self.manager();batch=m.submit(['s'],start_worker=False);m.run_task(batch['task_ids'][0])
        self.assertEqual(self.stock()['status'],'completed')
        self.assertEqual(m.history()[0]['state'],'completed')
        self.assertEqual(json.loads(self.stock()['score_card_json'])['analysis_metadata']['schema_version'],1)
        self.assertEqual(m.progress()['completed'],1)
    def test_cancelled_queue_never_calls_provider(self):
        with patch('__main__.result') as provider:
            m=self.manager(analyze=provider);task=m.submit(['s'],start_worker=False)['task_ids'][0];m.cancel('s');m.run_task(task)
            provider.assert_not_called()
        self.assertEqual(m.history()[0]['state'],'cancelled')
    def test_cancel_inflight_ignores_late_output(self):
        entered=threading.Event();release=threading.Event()
        def slow(*args):entered.set();release.wait(2);return {}
        m=self.manager(analyze=slow);m.submit(['s']);self.assertTrue(entered.wait(1));m.cancel('s');release.set()
        wait_until(lambda:m._queue.unfinished_tasks==0)
        self.assertEqual(self.stock()['error_message'],'用户取消');self.assertEqual(m.history()[0]['state'],'cancelled')
    def test_changed_record_cannot_accept_old_result(self):
        def changed(*args):
            with get_db() as c:c.execute("UPDATE stocks SET end_date='2026-03-10',status='pending',analysis_task_id=NULL WHERE id='s'")
            return result()
        m=self.manager(analyze=changed);task=m.submit(['s'],start_worker=False)['task_ids'][0];m.run_task(task)
        self.assertEqual(self.stock()['status'],'pending');self.assertIsNone(self.stock()['score_card_json'])
        self.assertEqual(m.history()[0]['state'],'cancelled')
    def test_deleted_record_is_not_recreated(self):
        def deleted(*args):
            with get_db() as c:c.execute("DELETE FROM stocks WHERE id='s'")
            return result()
        m=self.manager(analyze=deleted);task=m.submit(['s'],start_worker=False)['task_ids'][0];m.run_task(task)
        with get_db() as c:self.assertIsNone(c.execute("SELECT * FROM stocks WHERE id='s'").fetchone())
    def test_invalid_provider_output_is_visible_failure(self):
        m=self.manager(analyze=lambda *args:{'score_card':{}});task=m.submit(['s'],start_worker=False)['task_ids'][0];m.run_task(task)
        self.assertEqual(m.history()[0]['state'],'failed');self.assertEqual(self.stock()['status'],'error')
        self.assertTrue(self.stock()['error_message'])
    def test_fundamental_failure_does_not_abort_analysis(self):
        m=self.manager();m.fundamentals=lambda sid:(_ for _ in ()).throw(ValueError('offline'))
        task=m.submit(['s'],with_fundamentals=True,start_worker=False)['task_ids'][0];m.run_task(task)
        self.assertEqual(self.stock()['status'],'completed')
    def test_restart_marks_interrupted_without_replay(self):
        m=self.manager();m.submit(['s'],start_worker=False);self.assertEqual(m.recover_interrupted(),1)
        self.assertEqual(m.history()[0]['state'],'interrupted');self.assertEqual(self.stock()['status'],'error')
        self.assertFalse(m.progress()['running'])
    def test_one_worker_serializes_external_calls(self):
        entered=threading.Event();release=threading.Event();calls=[]
        def slow(sym,*args):calls.append(sym);entered.set();release.wait(2);return result()
        self.add_stock('other');m=self.manager(analyze=slow);m.submit(['s','other']);self.assertTrue(entered.wait(1))
        self.assertEqual(len(calls),1);release.set();wait_until(lambda:m._queue.unfinished_tasks==0)
        self.assertEqual(len(calls),2)
    def test_contract_adapter_allows_alternative_backend(self):
        from web.services import analysis_contract,analysis
        class Fake:
            name='image-test'
            def analyze(self,*args):return result()
        with patch.object(analysis_contract,'_backend',Fake()):
            self.assertEqual(analysis.analyze_stock('TEST')['engine'],'image-test')
    def test_database_rollback_does_not_change_csv(self):
        before=config.LABELED_CASES_CSV.read_bytes()
        with self.assertRaises(ValueError):
            with get_db() as c:
                c.execute("UPDATE stocks SET symbol_name='rolled back' WHERE id='s'")
                raise ValueError('rollback')
        self.assertEqual(config.LABELED_CASES_CSV.read_bytes(),before)
    def test_export_failure_keeps_saved_label_and_can_retry(self):
        from fastapi.testclient import TestClient
        from web.app import app
        from web.services.export import projection_status
        client=TestClient(app)
        with patch('web.services.export.os.replace',side_effect=PermissionError('read only')):
            response=client.put('/api/stocks/s/label',json={'dl_grade':'S','reason':'saved'})
        self.assertEqual(response.status_code,200);self.assertEqual(response.headers['X-CSV-Sync-Pending'],'1')
        with get_db() as c:self.assertEqual(c.execute("SELECT reason FROM labels WHERE stock_id='s'").fetchone()[0],'saved')
        self.assertTrue(projection_status()['pending'])
        self.assertEqual(client.post('/api/export/sync').status_code,200)
        self.assertFalse(projection_status()['pending']);self.assertIn('saved',config.LABELED_CASES_CSV.read_text())
    def test_concurrent_saves_csv_matches_committed_database(self):
        from concurrent.futures import ThreadPoolExecutor
        from web.services.export import projection_status
        with get_db() as c:c.execute("INSERT INTO labels(id,stock_id,reason,created_at,updated_at) VALUES ('l','s','','now','now')")
        def save(i):
            with get_db() as c:c.execute("UPDATE labels SET reason=? WHERE stock_id='s'",(f'entry-{i}',))
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(save,range(12)))
        with get_db() as c:last=c.execute("SELECT reason FROM labels WHERE stock_id='s'").fetchone()[0]
        self.assertIn(last,config.LABELED_CASES_CSV.read_text());self.assertFalse(projection_status()['pending'])
    def test_lifecycle_health_and_shutdown(self):
        from fastapi.testclient import TestClient
        from web.app import app
        with TestClient(app) as client:
            response=client.get('/api/health');self.assertEqual(response.status_code,200)
            self.assertTrue(response.json()['analysis']['worker_alive']);self.assertFalse(response.json()['scheduler']['enabled'])
            self.assertTrue(response.headers['X-Request-ID'])
        self.assertIsNone(__import__('web.services.analysis_tasks',fromlist=['_manager'])._manager)
    def test_foreign_origin_mutation_rejected(self):
        from fastapi.testclient import TestClient
        from web.app import app
        c=TestClient(app)
        self.assertEqual(c.post('/api/trading/reset',headers={'Origin':'https://untrusted.example'}).status_code,403)
        self.assertEqual(c.post('/api/trading/reset',headers={'Origin':'http://testserver'}).status_code,200)
    def test_import_marker_survives_tag_deletion(self):
        from scripts.serve import _import_labeled_cases
        config.LABELED_CASES_CSV.write_text('symbol,end_date,label_DL\nAAPL,2026-03-09,S\n')
        _import_labeled_cases()
        with get_db() as c:
            c.execute("DELETE FROM stocks WHERE end_date IS NOT NULL")
            c.execute("DELETE FROM tags WHERE name='历史导入'")
        _import_labeled_cases()
        with get_db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM labels').fetchone()[0],0)
    def test_same_database_runtime_lock_rejects_second_instance(self):
        from web.services.runtime import acquire_runtime_lock
        lock=acquire_runtime_lock()
        try:
            with self.assertRaises(RuntimeError):acquire_runtime_lock()
        finally:lock.release()

    def test_backup_roundtrip_preserves_labels_and_charts(self):
        from scripts.backup import create_backup,restore_backup,verify_backup
        chart=config.CHARTS_DIR/'fixture.png';chart.parent.mkdir();chart.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        with get_db() as c:
            c.execute("UPDATE stocks SET chart_path=? WHERE id='s'",(str(chart),))
            c.execute("INSERT INTO labels(id,stock_id,dl_grade,reason,created_at,updated_at) VALUES ('l','s','S','backup','now','now')")
        backup=Path(self.tmp.name)/'backup';create_backup(backup);verify_backup(backup)
        restored=restore_backup(backup,Path(self.tmp.name)/'restored')
        import sqlite3
        with sqlite3.connect(restored) as c:
            self.assertEqual(c.execute('SELECT reason FROM labels').fetchone()[0],'backup')
            new_chart=Path(c.execute('SELECT chart_path FROM stocks').fetchone()[0])
        self.assertTrue(new_chart.is_relative_to(restored.parent));self.assertEqual(new_chart.read_bytes(),chart.read_bytes())
    def test_backup_detects_corruption_and_refuses_overwrite(self):
        from scripts.backup import create_backup,restore_backup,verify_backup
        backup=Path(self.tmp.name)/'backup';create_backup(backup)
        with self.assertRaises(ValueError):restore_backup(backup,Path(self.tmp.name))
        (backup/'labeled_cases.csv').write_text('corrupt')
        with self.assertRaises(ValueError):verify_backup(backup)
    def test_api_pagination_and_global_sort(self):
        from fastapi.testclient import TestClient
        from web.app import app
        c=TestClient(app)
        c.post('/api/stocks/import',json={'symbols':['ZZZ','AAA','MMM'],'end_date':'2026-03-09','tags':['same','same']})
        response=c.get('/api/stocks',params={'sort_field':'symbol','sort_order':'asc','page_size':1,'page':2})
        self.assertEqual(response.status_code,200);self.assertEqual(response.json()['total'],3)
        self.assertEqual(response.json()['items'][0]['symbol'],'MMM')
        self.assertEqual(c.get('/api/stocks',params={'sort_field':'bad SQL'}).status_code,422)
    def test_api_reports_queue_and_duplicate_conflict(self):
        from fastapi.testclient import TestClient
        from web.app import app
        manager=get_task_manager();entered=threading.Event();release=threading.Event()
        def slow(*args):entered.set();release.wait(2);return result()
        manager.analyze=slow;client=TestClient(app)
        accepted=client.post('/api/stocks/s/analyze');self.assertEqual(accepted.status_code,202);self.assertTrue(accepted.json()['task_ids'])
        self.assertTrue(entered.wait(1));self.assertEqual(client.post('/api/stocks/s/analyze').status_code,409)
        self.assertTrue(client.post('/api/stocks/s/stop-analyze').json()['stopped']);release.set()
        wait_until(lambda:manager._queue.unfinished_tasks==0)
        self.assertEqual(client.get('/api/stocks/tasks').json()[0]['state'],'cancelled')
    def test_http_error_contains_request_id_and_no_traceback(self):
        from fastapi.testclient import TestClient
        from web.app import app
        with patch('web.app.get_connection',side_effect=RuntimeError('PRIVATE_PATH_SECRET')):
            response=TestClient(app).get('/api/health')
        self.assertEqual(response.status_code,500);self.assertTrue(response.json()['request_id'])
        self.assertEqual(response.headers['X-Request-ID'],response.json()['request_id']);self.assertNotIn('PRIVATE_PATH_SECRET',response.text)
    def test_chart_outside_managed_directory_is_not_served(self):
        from fastapi.testclient import TestClient
        from web.app import app
        chart=Path(self.tmp.name)/'private.txt';chart.write_text('private')
        with get_db() as c:c.execute("UPDATE stocks SET chart_path=? WHERE id='s'",(str(chart),))
        self.assertEqual(TestClient(app).get('/api/stocks/s/chart').status_code,404)
    def test_path_env_rejects_control_characters(self):
        import os
        default=Path(self.tmp.name)/'logs'
        for bad in (f'{default}\n', f'{default}\r', f'{default}\\012'):
            with patch.dict(os.environ, {'ZQ_LOG_DIR': bad}):
                with self.assertRaises(ValueError):
                    config._path('ZQ_LOG_DIR', default)
        with patch.dict(os.environ, {'ZQ_LOG_DIR': f'  {default}  '}):
            self.assertEqual(config._path('ZQ_LOG_DIR', default), default.resolve())

if __name__=='__main__':unittest.main()
