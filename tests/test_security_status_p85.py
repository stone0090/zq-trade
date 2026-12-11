"""Isolated actual API/service acceptance; never calls providers or notifications."""
import unittest,sys,hashlib,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services import security_status as service
from web.services.two_layer_scan import daily_start,daily_pending,failure,record
from web.services.analysis_tasks import AnalysisTaskManager,TaskConflict
from web.app import app
from fastapi.testclient import TestClient
class SecurityTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();self.data=patch.object(config,'DATA_DIR',Path(self.tmp.name)/'data');self.data.start();self.client=TestClient(app)
  self.network=patch('requests.sessions.Session.request',side_effect=AssertionError('No network'));self.network.start()
  with get_db() as c:
   c.execute("UPDATE stocks SET symbol='601198',market='cn',monitoring_state='enabled' WHERE id='s'")
   c.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,created_at) VALUES('u','00020','hk','enabled','2026-10-07')")
 def tearDown(self):
  self.client.close();self.network.stop();self.data.stop();super().tearDown()
 def rows(self,q):
  with get_db() as c:return [dict(r) for r in c.execute(q)]
 def apply(self):
  r=self.client.post('/api/scanner/security-status/import-601198');self.assertEqual(r.status_code,200,r.text);return r.json()
 def task(self):
  day=daily_start()
  with get_db() as c:
   c.execute("INSERT INTO scan_runs(id,source,started_at,total) VALUES('r','manual','2026-10-07',1)")
   c.execute('INSERT INTO scan_run_layers VALUES(?,?,?)',('r','daily',day))
  return {'id':'t','stock_id':'u','scan_run_id':'r'},day
 def test_real_announcement_hash_idempotence_and_membership_preservation(self):
  before=self.rows('select * from stocks');e=self.apply();self.assertEqual(e['source_sha256'],service.SHA);self.assertEqual(e['last_trading_day'],'2026-09-14');self.assertEqual(e['id'],self.apply()['id']);self.assertEqual(before,self.rows('select * from stocks'))
  self.assertEqual(hashlib.sha256(Path(e['source_path']).read_bytes()).hexdigest(),service.SHA)
 def test_suspended_daily_not_retried_unknown_security_stays_pending(self):
  day=daily_start();self.apply();self.assertEqual(daily_pending(day),['u']);self.assertEqual(self.rows("select state,retry_at from scan_daily_targets where stock_id='s'")[0],{'state':'suspended','retry_at':None})
  r=self.client.post('/api/scanner/daily',json={'stock_ids':['s']});self.assertEqual(r.status_code,400,r.text);self.assertEqual(self.rows('select * from analysis_tasks'),[])
 def test_worker_entry_requires_explicit_historical_cutoff(self):
  self.apply();m=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
  with self.assertRaises(TaskConflict):m.submit(['s'],start_worker=False)
  with self.assertRaises(TaskConflict):m.submit(['s'],purpose='scan',start_worker=False)
  with get_db() as c:
   c.execute("INSERT INTO stocks(id,symbol,market,end_date,created_at) VALUES('h','601198','cn','2026-09-14 15:00:00','2026-10-07')")
   c.execute("INSERT INTO stocks(id,symbol,market,end_date,created_at) VALUES('bad','601198','cn','2026-09-16','2026-10-07')")
  self.assertEqual(m.submit(['h'],start_worker=False)['total'],1)
  with self.assertRaises(TaskConflict):m.submit(['bad'],start_worker=False)
 def test_timeout_retains_unknown_and_bounded_retry(self):
  task,day=self.task()
  with get_db() as c:
   for i in range(4):failure(c,task,'network timeout')
   self.assertIsNone(service.state(c,'u'));self.assertFalse(service.blocked(c,'u'))
  r=self.rows("select * from scan_daily_targets where stock_id='u'")[0];self.assertEqual(r['state'],'failed');self.assertEqual(r['failures'],4);self.assertIsNone(r['retry_at']);self.assertNotIn('u',daily_pending(day))
  bad=self.client.put('/api/settings',json={'items':[{'key':'scan_daily_max_attempts','value':'0'}]});self.assertEqual(bad.status_code,400)
  hot=self.client.put('/api/settings',json={'items':[{'key':'scan_daily_max_attempts','value':'5'}]});self.assertEqual(hot.status_code,200,hot.text)
  self.assertIn('u',daily_pending(day))
 def test_new_explicit_evidence_restores_without_rewriting_old_evidence(self):
  day=daily_start();old=self.apply();root=config.DATA_DIR/'security-sources';root.mkdir(exist_ok=True,parents=True);f=root/'synthetic-resumption.txt';f.write_text('ISOLATED FIXTURE: verified resumption effective 2026-09-16')
  body={'symbol':'601198','market':'cn','status':'tradable','effective_from':'2026-09-16','source_path':str(f),'source_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'source_url':'https://example.test/isolated-resumption','reviewer':'isolated-test-reviewer','statement':'synthetic isolated resumption','explicit_source_review':True}
  r=self.client.post('/api/scanner/security-status/evidence',json=body);self.assertEqual(r.status_code,200,r.text);self.assertIn('s',daily_pending(day));self.assertEqual(len(self.rows('select * from security_status_evidence')),2)
  with get_db() as c:self.assertFalse(service.blocked(c,'s'))
  body['source_sha256']=old['source_sha256'];body['source_path']=old['source_path'];self.assertEqual(self.client.post('/api/scanner/security-status/evidence',json=body).status_code,400)
 def test_late_result_cannot_refocus_or_notify_and_freshness_unchanged(self):
  from test_scanner import ScannerTests
  from web.services.opportunities import record_result
  task,day=self.task();task.update(stock_id='s',purpose='scan',symbol='601198',end_date=None)
  self.apply();config.CHARTS_DIR.mkdir(parents=True,exist_ok=True);result=ScannerTests.result(None)
  with get_db() as c:
   record(c,task,'late',result,'2026-10-07T04:00:00');record_result(c,task,result,config.CHARTS_DIR)
  self.assertFalse(self.rows('select * from scan_focus'));self.assertFalse(self.rows('select * from notification_outbox'))
  from web.services.market_clock import validate_data_time
  from datetime import datetime,timezone
  with self.assertRaises(ValueError):validate_data_time('cn','2026-09-14 15:00:00',datetime(2026,10,7,tzinfo=timezone.utc))
 def test_page_and_source_status_keep_history_label(self):
  self.apply();r=self.client.get('/stocks/s?from_page=universe');self.assertEqual(r.status_code,200);self.assertIn('已证实连续停牌',r.text);self.assertIn(service.SHA,r.text)
  r=self.client.get('/api/scanner/instruments/s/security-status');self.assertEqual(r.json()['evidence']['status'],'suspended');self.assertIsNone(self.client.get('/api/scanner/instruments/u/security-status').json()['evidence'])

 def test_future_effective_evidence_requires_recheck_on_effective_day(self):
  e=self.apply();body={'symbol':'601198','market':'cn','status':'tradable','effective_from':'2099-01-01','source_path':e['source_path'],'source_sha256':e['source_sha256'],'source_url':e['source_url'],'reviewer':'isolated-test','statement':'future change','explicit_source_review':True}
  r=self.client.post('/api/scanner/security-status/evidence',json=body);self.assertEqual(r.status_code,400,r.text);self.assertIn('未来生效',r.text)
  with get_db() as c:self.assertTrue(service.blocked(c,'s'))
 def test_missing_or_tampered_resumption_evidence_fails_closed(self):
  self.apply();root=config.DATA_DIR/'security-sources';f=root/'resume.txt';f.write_text('isolated new verified resumption')
  e=service.apply('601198','cn','tradable','2026-09-16',None,str(f),hashlib.sha256(f.read_bytes()).hexdigest(),'https://example.test/resume','isolated-reviewer','isolated source review')
  with get_db() as c:self.assertFalse(service.blocked(c,'s'))
  saved=Path(e['source_path']);saved.write_text('tampered')
  with get_db() as c:self.assertTrue(service.blocked(c,'s'));self.assertEqual(service.state(c,'s')['status'],'evidence_unverified')
  saved.unlink()
  with get_db() as c:self.assertTrue(service.blocked(c,'s'));self.assertFalse(service.state(c,'s')['source_verified'])
  day=daily_start();self.assertNotIn('s',daily_pending(day))

 def test_suspension_cancels_preexisting_outbox_without_sending(self):
  from test_scanner import ScannerTests
  from web.services.opportunities import record_result
  from web.services.alert_delivery import deliver_due
  from unittest.mock import Mock
  with get_db() as c:c.execute("UPDATE stocks SET symbol='TEST',market='us' WHERE id='s'")
  config.CHARTS_DIR.mkdir(parents=True,exist_ok=True)
  result=ScannerTests.result(None)
  # Fixed live-session fixture; live freshness itself is tested separately.
  with patch('web.services.market_clock.validate_analysis_time',return_value='live'):
   with get_db() as c:record_result(c,{'id':'old','stock_id':'s','purpose':'scan','scan_run_id':None},result,config.CHARTS_DIR)
  self.assertTrue(self.rows("select * from notification_outbox where state='pending'"))
  f=config.DATA_DIR/'security-sources'/'fixture.txt';f.parent.mkdir(parents=True,exist_ok=True);f.write_text('isolated test suspension')
  service.apply('TEST','us','suspended','2026-09-15','2026-09-14',str(f),hashlib.sha256(f.read_bytes()).hexdigest(),'https://example.test/suspend','isolated-reviewer','isolated fixture only')
  notifier=Mock()
  with patch('web.services.alert_delivery.get_notifier',return_value=notifier):self.assertEqual(deliver_due(),0)
  notifier.send_card.assert_not_called();self.assertFalse(self.rows("select * from notification_outbox where state in ('pending','failed','sending')"));self.assertEqual(len(self.rows('select * from scan_results')),1)
 def test_normal_security_worker_path_is_preserved(self):
  from test_scanner import ScannerTests
  with get_db() as c:c.execute("UPDATE stocks SET symbol='TEST',market='us' WHERE id='s'")
  config.CHARTS_DIR.mkdir(parents=True,exist_ok=True)
  m=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:ScannerTests.result(None))
  batch=m.submit(['s'],purpose='scan',start_worker=False)
  with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):m.run_task(batch['task_ids'][0])
  self.assertEqual(self.rows('select state from analysis_tasks')[0]['state'],'completed');self.assertTrue(self.rows('select * from scan_results'));self.assertTrue(self.rows('select * from opportunities'))

 def test_shared_official_source_GT_and_completed_daily_are_preserved(self):
  from web.services import index_universe
  index_universe.import_snapshot(str(Path(__file__).parent/'fixtures/p81-official'))
  day=daily_start()
  with get_db() as c:
   c.execute("INSERT INTO labels(id,stock_id,dl_grade,created_at,updated_at) VALUES('isolated-GT','s','S','2026-09-14','2026-09-14')")
   c.execute("UPDATE scan_daily_targets SET state='completed',result_id='isolated-old-result' WHERE stock_id='s'")
  official=self.rows('select * from universe_index_memberships');gt=self.rows('select * from labels');self.apply()
  self.assertEqual(official,self.rows('select * from universe_index_memberships'));self.assertEqual(gt,self.rows('select * from labels'));self.assertEqual(self.rows("select state,result_id from scan_daily_targets where stock_id='s'")[0],{'state':'completed','result_id':'isolated-old-result'})
  self.assertNotIn('s',daily_pending(day));self.assertEqual(self.rows("select monitoring_state from stocks where id='s'")[0]['monitoring_state'],'enabled')
