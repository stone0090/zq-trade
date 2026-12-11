"""Isolated entry routing tests, not market-opportunity or teacher-GT evidence."""
import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from unittest.mock import patch
from fastapi.testclient import TestClient
from test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web import config
from web.app import app
from web.services.analysis_tasks import AnalysisTaskManager

class NormalEntryTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp()
  self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
  with get_db() as c:
   c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
   c.execute("INSERT INTO stocks(id,symbol,market,end_date,status,created_at) VALUES('historical','AAPL','us','2026-03-09','pending','2026-10-01')")
  self.patches=[patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.routes.stocks.get_task_manager',return_value=self.manager)]
  original=self.manager.submit
  self.patches.append(patch.object(self.manager,'submit',side_effect=lambda ids,**kw:original(ids,**{**kw,'start_worker':False})))
  for p in self.patches:p.start()
  self.client=TestClient(app) # No lifespan; no external workers or quotes.
 def tearDown(self):
  self.manager.shutdown()
  for p in reversed(self.patches):p.stop()
  super().tearDown()
 def rows(self,sql):
  with get_db() as c:return [dict(r) for r in c.execute(sql)]
 def assert_daily(self):
  tasks=self.rows('SELECT * FROM analysis_tasks');self.assertEqual(len(tasks),1)
  self.assertEqual(tasks[0]['purpose'],'scan');self.assertIsNone(tasks[0]['end_date'])
  layers=self.rows('SELECT * FROM scan_run_layers');self.assertEqual(layers[0]['layer'],'daily')
  contexts=self.rows('SELECT * FROM scan_task_contexts');self.assertEqual(len(contexts),1)
  from web.services.scan_context import load
  with get_db() as c:ctx=load(c,tasks[0]['id'])
  self.assertEqual(ctx['evaluation_stage'],'daily_pool');self.assertEqual(ctx['direction'],'long');self.assertEqual(ctx['branch'],'ordinary')
  self.assertFalse(self.rows('SELECT * FROM scan_focus'));self.assertFalse(self.rows('SELECT * FROM notification_outbox'))
  self.assertFalse(self.rows('SELECT * FROM labels'))
 def assert_attention(self):
  tasks=self.rows('SELECT * FROM analysis_tasks');self.assertEqual(len(tasks),1)
  self.assertEqual(self.rows('SELECT * FROM scan_run_layers')[0]['layer'],'attention')
  from web.services.scan_context import load
  with get_db() as c:ctx=load(c,tasks[0]['id'])
  self.assertEqual(ctx['direction'],'auto');self.assertEqual(ctx['evaluation_stage'],'entry_review')
  self.assertFalse(self.rows('SELECT * FROM visual_jobs'));self.assertFalse(self.rows('SELECT * FROM labels'))
 def test_compatibility_scan_cannot_dispatch_legacy(self):
  r=self.client.post('/api/scanner/scan',json={});self.assertEqual(r.status_code,202);self.assertEqual(r.json()['evaluation_stage'],'entry_review');self.assert_attention()
 def test_selected_daily_has_same_context(self):
  self.assertEqual(self.client.post('/api/scanner/daily',json={'stock_ids':['s']}).status_code,202);self.assert_daily()
 def test_live_detail_reanalysis_uses_daily(self):
  self.assertEqual(self.client.post('/api/stocks/s/analyze').status_code,202);self.assert_attention()
 def test_batch_live_reanalysis_uses_daily(self):
  self.assertEqual(self.client.post('/api/stocks/analyze',json={'stock_ids':['s']}).status_code,202);self.assert_attention()
 def test_historical_analysis_does_not_enroll_coverage(self):
  self.manager.analyze=lambda *a:None # routing test; historical provider/replay is tested separately
  with patch('web.services.gt_inputs.prepare'):r=self.client.post('/api/stocks/historical/analyze')
  self.assertEqual(r.status_code,202)
  task=self.rows('SELECT * FROM analysis_tasks')[0];self.assertEqual(task['purpose'],'analysis');self.assertEqual(task['end_date'],'2026-03-09')
  for table in ['scan_daily_batches','scan_daily_targets','scan_run_layers','scan_task_contexts','scan_focus','notification_outbox']:
   self.assertFalse(self.rows('SELECT * FROM '+table))
 def test_mixed_batch_rejected_before_any_submission(self):
  self.assertEqual(self.client.post('/api/stocks/analyze',json={'stock_ids':['s','historical']}).status_code,400)
  self.assertFalse(self.rows('SELECT * FROM analysis_tasks'));self.assertFalse(self.rows('SELECT * FROM scan_daily_batches'))
 def test_disabled_or_historical_cannot_use_normal_scan(self):
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='paused' WHERE id='s'")
  for ids in [['s'],['historical'],['absent'],[]]:
   self.assertEqual(self.client.post('/api/scanner/scan',json={'stock_ids':ids}).status_code,400)
  self.assertFalse(self.rows('SELECT * FROM analysis_tasks'));self.assertFalse(self.rows('SELECT * FROM scan_daily_batches'))
 def test_completed_daily_resumed_without_duplicate_but_selected_refreshes(self):
  from web.services.two_layer_scan import daily_start
  day=daily_start()
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='completed',result_id='immutable-old-result'")
  self.assertEqual(self.client.post('/api/scanner/daily',json={}).json()['submitted'],0)
  self.assertEqual(self.client.post('/api/scanner/daily',json={'stock_ids':['s']}).json()['submitted'],1)
  self.assert_daily();self.assertEqual(self.rows('SELECT * FROM scan_daily_targets')[0]['result_id'],'immutable-old-result')
 def test_newly_enabled_selected_instrument_extends_coverage(self):
  from web.services.two_layer_scan import daily_start
  daily_start()
  with get_db() as c:c.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,status,created_at) VALUES('new','MSFT','us','enabled','pending','2026-10-01')")
  self.assertEqual(self.client.post('/api/scanner/daily',json={'stock_ids':['new']}).json()['submitted'],1)
  self.assertEqual(self.rows('SELECT * FROM scan_daily_batches')[0]['total'],2)
  self.assertEqual(len(self.rows('SELECT * FROM scan_daily_targets')),2)
 def test_focus_entry_does_not_promote_unknown_or_create_pool(self):
  self.assertEqual(self.client.post('/api/scanner/focus-scan',json={}).json()['submitted'],0)
  self.assertFalse(self.rows('SELECT * FROM analysis_tasks'));self.assertFalse(self.rows('SELECT * FROM scan_focus'))

 def research_parent(self,stage):
  from web.services.scanner import submit_research_parent
  with patch('web.services.analysis_tasks.get_task_manager',return_value=self.manager):
   batch=submit_research_parent('s',stage)
  return batch['task_ids'][0]
 def research_result(self,tid,stage):
  from test_scanner import ScannerTests
  config.CHARTS_DIR.mkdir(exist_ok=True)
  r=ScannerTests.result(self)
  r['score_card']['joint_judgement']={'decision':'WATCH_CANDIDATE' if stage=='daily_pool' else 'ENTRY_CANDIDATE','input_binding':{'task_id':tid,'evaluation_stage':stage},'issues':[], 'notification_eligible':True}
  return r
 def test_research_daily_WATCH_record_cannot_enroll_normal_focus(self):
  from web.services.two_layer_scan import record
  from datetime import datetime
  tid=self.research_parent('daily_pool');task=self.rows('SELECT * FROM analysis_tasks')[0]
  with get_db() as c:kind=record(c,task,'research-result',self.research_result(tid,'daily_pool'),datetime.now().isoformat())
  self.assertEqual(kind,'research');self.assertFalse(self.rows('SELECT * FROM scan_focus'))
  import json
  a=json.loads(self.rows('SELECT * FROM scan_condition_states')[0]['assessment_json']);self.assertEqual(a['state'],'WATCH_CANDIDATE');self.assertEqual(a['usage'],'research');self.assertFalse(a['normal_pool_eligible'])
 def test_research_publish_both_stages_preserves_normal_stock_and_ledgers(self):
  from web.services.two_layer_scan import daily_start
  from datetime import datetime
  import json
  daily_start()
  with get_db() as c:
   c.execute("UPDATE scan_daily_targets SET state='completed',result_id='normal-result'")
   c.execute("INSERT INTO scan_focus VALUES('s','normal-result','2026-10-01','2000-01-01','2099-01-01','2030-01-01','normal pool')")
  from web.services.opportunities import record_result
  with patch('web.services.market_clock.validate_analysis_time',return_value='live'),get_db() as c:
   record_result(c,{'id':'normal-baseline','stock_id':'s','scan_run_id':None},self.research_result('normal-baseline','entry_review')|{'score_card':__import__('entry_timing_fixture').current_entry_card()},config.CHARTS_DIR)
  opportunities=self.rows('SELECT * FROM opportunities');outbox=self.rows('SELECT * FROM notification_outbox');self.assertEqual(len(opportunities),1)
  before=self.stock();targets=self.rows('SELECT * FROM scan_daily_targets');focus=self.rows('SELECT * FROM scan_focus')
  for stage in ['daily_pool','entry_review']:
   tid=self.research_parent(stage);self.assertEqual(self.stock(),before)
   self.manager.analyze=lambda *args:self.research_result(tid,stage)
   with patch('web.services.market_clock.validate_analysis_time',return_value='live'):
    self.manager.run_task(tid)
   task=next(r for r in self.rows('SELECT * FROM analysis_tasks') if r['id']==tid);self.assertEqual(task['state'],'completed',task)
   self.assertEqual(self.stock(),before);self.assertEqual(self.rows('SELECT * FROM scan_daily_targets'),targets);self.assertEqual(self.rows('SELECT * FROM scan_focus'),focus)
   self.assertEqual(self.rows('SELECT * FROM opportunities'),opportunities);self.assertEqual(self.rows('SELECT * FROM notification_outbox'),outbox)
   for table in ['visual_jobs','labels']:self.assertFalse(self.rows('SELECT * FROM '+table))
  results=self.rows("SELECT * FROM scan_results WHERE task_id!='normal-baseline'");self.assertEqual(len(results),2)
  self.assertTrue(all(json.loads(r['result_json'])['usage']=='research' for r in results))
  from web.services.scan_conditions import save_failure
  with get_db() as c:save_failure(c,{'id':'normal-failure','stock_id':'s','scan_run_id':None},'focus','isolated normal failure',datetime.now().isoformat())
  failure=next(r for r in self.rows('SELECT * FROM scan_condition_states') if r['task_id']=='normal-failure')
  baseline=self.rows("SELECT id FROM scan_results WHERE task_id='normal-baseline'")[0]['id']
  self.assertEqual(json.loads(failure['assessment_json'])['last_valid_result_id'],baseline)
 def test_research_failure_does_not_change_normal_retry_or_pool(self):
  tid=self.research_parent('entry_review');before=self.stock()
  self.manager.analyze=lambda *args:(_ for _ in ()).throw(ValueError('isolated research failure'))
  self.manager.run_task(tid);self.assertEqual(self.stock(),before)
  self.assertEqual(self.rows('SELECT * FROM analysis_tasks')[0]['state'],'failed')
  self.assertFalse(self.rows('SELECT * FROM notification_outbox'));self.assertFalse(self.rows('SELECT * FROM scan_focus'))
  import json
  a=json.loads(self.rows('SELECT * FROM scan_condition_states')[0]['assessment_json']);self.assertEqual(a['usage'],'research')

if __name__=='__main__':unittest.main()
