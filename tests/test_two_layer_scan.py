"""Isolated synthetic dispatch tests; never teacher GT or external notification."""
import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from unittest.mock import patch
from datetime import datetime,timedelta
import test_scanner as helpers
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.scanner import submit_scan
from web.services.two_layer_scan import daily_start,daily_pending,record
class TwoLayerTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();config.CHARTS_DIR.mkdir();self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,limit=2,analyze=self.result)
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
  self.patches=[patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.scanner.market_open',return_value=True),patch('web.services.market_clock.market_open',return_value=True),patch('web.services.market_clock.validate_data_time')]
  for p in self.patches:p.start()
  original=self.manager.submit;self.submit_patch=patch.object(self.manager,'submit',side_effect=lambda ids,**kw:original(ids,**{**kw,'start_worker':False}));self.submit_patch.start()
 def tearDown(self):
  self.manager.shutdown();self.submit_patch.stop()
  for p in self.patches:p.stop()
  super().tearDown()
 result=helpers.ScannerTests.result
 query=helpers.ScannerTests.query
 def drain(self):
  while not self.manager._queue.empty():
   tid=self.manager._queue.get_nowait();self.manager.run_task(tid);self.manager._queue.task_done()
 def focus(self,sid='s',start='2000-01-01',end='2099-01-01',due='2000-01-01'):
  with get_db() as c:c.execute('INSERT INTO scan_focus VALUES(?,?,?,?,?,?,?)',(sid,'synthetic-source','2026-01-01',start,end,due,'工程候选，不是GT'))
 def test_full_daily_batch_survives_queue_limit_and_no_notification(self):
  with get_db() as c:
   for sid in ('a','b'):c.execute("INSERT INTO stocks(id,symbol,market,status,monitoring_state,created_at) VALUES(?,?, 'us','pending','enabled','2026-01-01')",(sid,sid.upper()))
  day=daily_start();out=submit_scan(daily_pending(day),layer='daily',day=day);self.assertEqual(out['submitted'],2);self.assertEqual(out['skipped'],1);self.drain()
  self.assertEqual(len(daily_pending(day)),1);submit_scan(daily_pending(day),layer='daily',day=day);self.drain();self.assertFalse(daily_pending(day));self.assertEqual(len(self.query('SELECT * FROM scan_daily_targets WHERE state="completed"')),3);self.assertFalse(self.query('SELECT * FROM notification_outbox'));self.assertFalse(self.query('SELECT * FROM labels'))
 def test_focus_does_not_scan_entire_universe_and_honors_due(self):
  self.focus();out=submit_scan(automatic=True,layer='focus');self.assertEqual(out['submitted'],1);self.drain()
  next_time=datetime.fromisoformat(self.query('SELECT * FROM scan_focus')[0]['next_check_at']);self.assertGreater(next_time,datetime.now());self.assertLessEqual(next_time,datetime.now()+timedelta(minutes=10));self.assertEqual((next_time-datetime(2000,1,1))%timedelta(minutes=10),timedelta(0));self.assertEqual(submit_scan(automatic=True,layer='focus')['submitted'],0)
 def test_future_and_expired_focus_are_not_scanned(self):
  self.focus(start='2090-01-01',end='2099-01-01');self.assertEqual(submit_scan(layer='focus')['submitted'],0)
  with get_db() as c:c.execute('DELETE FROM scan_focus')
  self.focus(end='2001-01-01');self.assertEqual(submit_scan(layer='focus')['submitted'],0)
 def test_closed_market_focus_skipped(self):
  self.focus()
  with patch('web.services.scanner.market_open',return_value=False):self.assertEqual(submit_scan(layer='focus')['submitted'],0)
 def test_crash_queued_target_is_recovered_without_false_completion(self):
  day=daily_start()
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='queued'")
  self.assertEqual(daily_pending(day),['s']);self.assertEqual(self.query('SELECT * FROM scan_daily_targets')[0]['state'],'pending')
 def test_failure_keeps_daily_target_and_real_retry_due(self):
  self.manager.analyze=lambda *a:(_ for _ in ()).throw(ValueError('工程连接失败'))
  day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain();row=self.query('SELECT * FROM scan_daily_targets')[0];self.assertEqual(row['state'],'failed');self.assertEqual(row['failures'],1);self.assertGreater(datetime.fromisoformat(row['retry_at']),datetime.now()+timedelta(minutes=1));self.assertIsNone(self.stock()['next_scan_at']);self.assertEqual(self.stock()['scan_failures'],0);self.assertFalse(daily_pending(day));self.assertFalse(self.query('SELECT * FROM notification_outbox'))
 def test_daily_future_selection_preserves_current_session_focus(self):
  self.focus();day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain();self.assertEqual(len(self.query('SELECT * FROM scan_focus')),2)
 def test_paused_daily_target_cancelled(self):
  day=daily_start()
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='paused' WHERE id='s'")
  self.assertFalse(daily_pending(day));self.assertEqual(self.query('SELECT * FROM scan_daily_targets')[0]['state'],'cancelled')

 def test_notification_cooldown_prevents_new_episode_spam(self):
  from unittest.mock import Mock
  from web.services.alert_delivery import deliver_due
  self.focus();submit_scan(layer='focus');self.drain();sink=Mock();sink.send_card.return_value=True
  with patch('web.services.alert_delivery.get_notifier',return_value=sink):
   self.assertEqual(deliver_due(),1)
   self.manager.analyze=lambda *args:self.result(key='explicit-second-engineering-episode')
   submit_scan(layer='focus');self.drain();self.assertEqual(deliver_due(),0)
  self.assertEqual(sink.send_card.call_count,1);self.assertTrue(self.query("SELECT * FROM notification_outbox WHERE last_error='同品种同方向提醒冷却中'"))
 def test_recent_valid_bar_cannot_deliver_during_lunch_or_close(self):
  from unittest.mock import Mock
  from web.services.alert_delivery import deliver_due
  self.focus();submit_scan(layer='focus');self.drain();sink=Mock()
  with patch('web.services.alert_delivery.get_notifier',return_value=sink),patch('web.services.market_clock.market_open',return_value=False):self.assertEqual(deliver_due(),0)
  sink.send_card.assert_not_called();self.assertEqual(self.query('SELECT * FROM notification_outbox')[0]['state'],'blocked')
 def test_no_focus_no_empty_scan_layer_records(self):
  submit_scan(automatic=True,layer='focus');self.assertFalse(self.query('SELECT * FROM scan_run_layers'))
 def test_china_holiday_focus_uses_next_exchange_session(self):
  with get_db() as c:
   c.execute("INSERT INTO scan_run_layers VALUES('test-day-run','daily','2026-10-06')")
   result=self.result();result.update(market='cn',last_data_time='2026-09-30T15:00:00+08:00')
   record(c,{'stock_id':'s','scan_run_id':'test-day-run'},'fixture-result',result,datetime.now().isoformat())
  row=self.query('SELECT * FROM scan_focus')[0];self.assertTrue(row['valid_from'].startswith('2026-10-08'));self.assertFalse(row['valid_until'].startswith('2026-10-01'))

 def test_daily_pending_TY_DN_enters_focus_but_second_layer_does_not_alert(self):
  from unittest.mock import Mock
  from web.services.alert_delivery import deliver_due
  def pending(*args):
   r=self.result(kind='candidate');r['grades']['ty_grade']='待定';return r
  self.manager.analyze=pending;day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  self.assertEqual(len(self.query('SELECT * FROM scan_focus')),1);self.assertFalse(self.query('SELECT * FROM notification_outbox'))
  with get_db() as c:c.execute("UPDATE scan_focus SET valid_from='2000-01-01',valid_until='2099-01-01',next_check_at='2000-01-01'")
  submit_scan(layer='focus');self.drain();sink=Mock()
  with patch('web.services.alert_delivery.get_notifier',return_value=sink):self.assertEqual(deliver_due(),0)
  sink.send_card.assert_not_called();self.assertFalse(self.query('SELECT * FROM notification_outbox'))

 def test_focus_interval_hot_change_preserves_failed_retry_and_future(self):
  from web.services.runtime_settings import save
  self.focus();submit_scan(layer='focus');self.drain()
  old=self.query('SELECT * FROM scan_focus')[0]['next_check_at']
  self.focus(start='2090-01-01',due='2090-01-01')
  with get_db() as c:save(c,[('focus_scan_interval_minutes','15')])
  rows=self.query('SELECT * FROM scan_focus ORDER BY valid_from')
  next_time=datetime.fromisoformat(rows[0]['next_check_at']);self.assertGreater(next_time,datetime.now());self.assertLessEqual(next_time,datetime.now()+timedelta(minutes=15));self.assertEqual((next_time-datetime(2000,1,1))%timedelta(minutes=15),timedelta(0));self.assertEqual(rows[1]['next_check_at'],'2090-01-01')
  with get_db() as c:
   c.execute("UPDATE stocks SET scan_failures=1 WHERE id='s'");save(c,[('focus_scan_interval_minutes','10')])
  self.assertEqual(self.query('SELECT * FROM scan_focus ORDER BY valid_from')[0]['next_check_at'],rows[0]['next_check_at'])

 def test_unverified_vision_cannot_create_or_deliver_notification(self):
  from unittest.mock import Mock
  from web.services.alert_delivery import deliver_due
  self.focus();submit_scan(layer='focus');self.drain()
  with get_db() as c:
   r=c.execute('SELECT id,result_json FROM scan_results').fetchone()
   import json
   data=json.loads(r['result_json']);data['engine']='vision-rules-v1';data.setdefault('score_card',{})['model_judgement_verified']=False
   from web.services.opportunities import classification
   self.assertNotEqual(classification(data),'trade')
   c.execute('UPDATE scan_results SET result_json=? WHERE id=?',(json.dumps(data),r['id']))
  sink=Mock()
  with patch('web.services.alert_delivery.get_notifier',return_value=sink):self.assertEqual(deliver_due(),0)
  sink.send_card.assert_not_called();self.assertEqual(self.query('SELECT * FROM notification_outbox')[0]['state'],'blocked')

 def test_us_beijing_23_daily_reserves_next_exchange_session(self):
  with get_db() as c:
   c.execute("INSERT INTO scan_run_layers VALUES('us-day','daily','2026-10-06')")
   r=self.result();r.update(market='us',last_data_time='2026-10-06T10:30:00-04:00')
   record(c,{'stock_id':'s','scan_run_id':'us-day'},'synthetic-us',r,'2026-10-06T23:00:00')
  row=self.query('SELECT * FROM scan_focus')[0];self.assertEqual(row['valid_from'],'2026-10-07T21:30:00');self.assertEqual(row['valid_until'],'2026-10-08T04:00:00')

 def test_daily_waiting_candidate_preserves_current_opportunity_and_pending_delivery(self):
  self.focus();submit_scan(layer='focus');self.drain()
  before=self.query('SELECT * FROM opportunities')[0];delivery=self.query('SELECT * FROM notification_outbox')[0]
  self.assertEqual(delivery['state'],'pending');self.assertEqual(before['active'],1)
  self.manager.analyze=lambda *args:self.result(kind='candidate')
  day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  self.assertEqual(self.query('SELECT * FROM opportunities'),[before])
  self.assertEqual(self.query('SELECT * FROM notification_outbox'),[delivery])
  self.assertEqual(len(self.query('SELECT * FROM scan_results')),2)
  self.assertEqual(self.query('SELECT * FROM scan_daily_targets')[0]['state'],'completed')

 def test_current_focus_rejection_still_expires_opportunity_and_pending_delivery(self):
  self.focus();submit_scan(layer='focus');self.drain()
  def rejected(*args):
   r=self.result(kind='candidate');r['grades']['dl_grade']='C';return r
  self.manager.analyze=rejected;submit_scan(layer='focus');self.drain()
  self.assertEqual(self.query('SELECT * FROM opportunities')[0]['active'],0)
  self.assertEqual(self.query('SELECT * FROM notification_outbox')[0]['state'],'cancelled')

 def test_daily_failure_preserves_current_evidence_shared_retry_fields_and_focus_due(self):
  self.focus();submit_scan(layer='focus');self.drain()
  with get_db() as c:c.execute("UPDATE scan_focus SET next_check_at='2000-01-01' WHERE stock_id='s'")
  opportunity=self.query('SELECT * FROM opportunities');outbox=self.query('SELECT * FROM notification_outbox');focus=self.query('SELECT * FROM scan_focus');stock=self.stock()
  self.manager.analyze=lambda *args:(_ for _ in ()).throw(ConnectionError('synthetic isolated network failure'))
  day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  self.assertEqual(self.query('SELECT * FROM opportunities'),opportunity);self.assertEqual(self.query('SELECT * FROM notification_outbox'),outbox);self.assertEqual(self.query('SELECT * FROM scan_focus'),focus)
  for key in ('scan_failures','next_scan_at','scan_error','last_scan_success_at'):self.assertEqual(self.stock()[key],stock[key])
  target=self.query('SELECT * FROM scan_daily_targets')[0];self.assertEqual(target['state'],'failed');self.assertEqual(target['failures'],1);self.assertFalse(daily_pending(day))
  self.assertEqual(self.query("SELECT * FROM analysis_tasks WHERE state='failed'")[0]['error_message'],'synthetic isolated network failure')
  self.manager.analyze=self.result;self.assertEqual(submit_scan(automatic=True,layer='focus')['submitted'],1);self.drain()
  self.assertEqual(self.query('SELECT * FROM scan_daily_targets')[0],target)

 def test_current_focus_failure_still_blocks_and_retries(self):
  self.focus();submit_scan(layer='focus');self.drain()
  self.manager.analyze=lambda *args:(_ for _ in ()).throw(ValueError('synthetic current analysis failure'))
  submit_scan(layer='focus');self.drain()
  self.assertEqual(self.query('SELECT * FROM opportunities')[0]['validity'],'unknown');self.assertEqual(self.query('SELECT * FROM notification_outbox')[0]['state'],'blocked')
  self.assertEqual(self.stock()['scan_failures'],1);self.assertEqual(self.query('SELECT * FROM scan_focus')[0]['next_check_at'],self.stock()['next_scan_at'])

 def test_daily_retry_backoff_uses_batch_counter_not_focus_counter(self):
  self.manager.analyze=lambda *args:(_ for _ in ()).throw(ValueError('synthetic daily analysis failure'))
  day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  with get_db() as c:
   c.execute("UPDATE scan_daily_targets SET retry_at='2000-01-01'")
   c.execute("UPDATE stocks SET scan_failures=5 WHERE id='s'")
  submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  row=self.query('SELECT * FROM scan_daily_targets')[0];self.assertEqual(row['failures'],2);self.assertGreater(datetime.fromisoformat(row['retry_at']),datetime.now()+timedelta(minutes=3));self.assertLess(datetime.fromisoformat(row['retry_at']),datetime.now()+timedelta(minutes=5));self.assertEqual(self.stock()['scan_failures'],5)

 def test_daily_retry_counter_migration_preserves_existing_target_and_is_idempotent(self):
  import sqlite3
  from web.services.two_layer_scan import migrate
  c=sqlite3.connect(':memory:')
  try:
   c.execute("CREATE TABLE scan_daily_targets(day TEXT,stock_id TEXT,state TEXT,result_id TEXT,retry_at TEXT,error TEXT,PRIMARY KEY(day,stock_id))")
   c.execute("INSERT INTO scan_daily_targets VALUES('2026-10-06','s','failed',NULL,'2090-01-01','original failure')")
   migrate(c);self.assertEqual(c.execute('SELECT state,retry_at,error,failures FROM scan_daily_targets').fetchone(),('failed','2090-01-01','original failure',0))
   c.execute('UPDATE scan_daily_targets SET failures=2');migrate(c);self.assertEqual(c.execute('SELECT failures FROM scan_daily_targets').fetchone()[0],2)
  finally:c.close()

 def test_condition_mapping_preserves_pending_unknown_B_and_explicit_negative(self):
  from web.services.scan_conditions import assessment
  r=self.result();r['grades'].update(lk_grade='B',ty_grade='C',dn_grade='C')
  r['score_card']={'ty_result':{'pending':True,'reasoning':['TY尚未形成']},'dn_result':{'pending':False,'reasoning':['明确动能不满足']},'dl_result':{'passed':True},'pt_result':{'passed':True},'sf_result':{'passed':True}}
  a=assessment(r,'daily_pool','source','task')
  self.assertEqual(a['conditions']['LK']['status'],'unknown');self.assertEqual(a['conditions']['TY']['status'],'not_yet');self.assertEqual(a['conditions']['DN']['status'],'not_met')
  self.assertIn('TY',a['waiting_items']);self.assertIn('LK',a['unknown_items']);self.assertIn('DN',a['explicit_rejections']);self.assertFalse(a['notification_eligible'])
  r['score_card']={};r['grades']['dn_grade']='待定';self.assertEqual(assessment(r,'entry_review','source','task')['conditions']['DN']['status'],'unknown')

 def test_SF2_waiting_adjustment_saved_without_numeric_threshold(self):
  from web.services.scan_conditions import assessment
  r=self.result();r['grades']['sf_grade']='2nd'
  a=assessment(r,'daily_pool','source','task')
  self.assertEqual(a['conditions']['SF']['status'],'not_yet');self.assertIn('SF',a['waiting_items']);self.assertEqual(a['release_adjustment']['status'],'unknown');self.assertIn('release_adjustment',a['unknown_items']);self.assertFalse(a['notification_eligible'])

 def test_focus_API_retains_selection_and_current_rejection_original_result_refs(self):
  import json
  from web.routes.scanner import focus_list
  day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  with get_db() as c:c.execute("UPDATE scan_focus SET valid_from='2000-01-01',valid_until='2099-01-01',next_check_at='2000-01-01'")
  selection=focus_list()['items'][0]['selection_assessment'];self.assertEqual(selection['evaluation_stage'],'daily_pool')
  def reject(*args):
   r=self.result();r['grades']['dn_grade']='C';r['score_card']['dn_result']={'passed':False,'pending':False,'reasoning':['工程明确否决']};return r
  self.manager.analyze=reject;submit_scan(layer='focus');self.drain()
  api=focus_list();item=api['items'][0];self.assertEqual(item['selection_assessment'],selection);latest=item['latest_assessment'];self.assertEqual(latest['evaluation_stage'],'entry_review');self.assertEqual(latest['conditions']['DN']['status'],'not_met');self.assertNotEqual(latest['result_id'],selection['result_id']);self.assertEqual(item['result_id'],selection['result_id']);self.assertFalse(self.query('SELECT * FROM notification_outbox'))
  raw=json.loads(self.query('SELECT result_json FROM scan_results WHERE id=?',latest['result_id'])[0]['result_json']);self.assertEqual(raw['grades']['dn_grade'],'C')

 def test_failed_focus_API_unknown_has_last_result_reference_without_new_grades(self):
  from web.routes.scanner import focus_list
  self.focus();submit_scan(layer='focus');self.drain();source=self.query('SELECT id FROM scan_results')[0]['id']
  self.manager.analyze=lambda *args:(_ for _ in ()).throw(ConnectionError('isolated failure, not teacher rejection'))
  submit_scan(layer='focus');self.drain();a=focus_list()['items'][0]['latest_assessment'];self.assertEqual(a['state'],'UNKNOWN');self.assertIsNone(a['result_id']);self.assertEqual(a['last_valid_result_id'],source);self.assertFalse(a['explicit_rejections']);self.assertTrue(all(x['grade'] is None and x['status']=='unknown' for x in a['conditions'].values()));self.assertEqual(len(self.query('SELECT * FROM scan_results')),1)

 def test_rejected_daily_result_is_exposed_by_API_even_when_not_in_focus(self):
  from fastapi.testclient import TestClient
  from web.app import app
  def reject(*args):
   r=self.result();r['grades']['dl_grade']='C';return r
  self.manager.analyze=reject;day=daily_start();submit_scan(daily_pending(day),layer='daily',day=day);self.drain()
  response=TestClient(app).get('/api/scanner/focus');self.assertEqual(response.status_code,200);api=response.json();self.assertFalse(api['items']);self.assertEqual(api['assessments'][0]['conditions']['DL']['status'],'not_met');self.assertEqual(api['assessments'][0]['evaluation_stage'],'daily_pool');self.assertFalse(api['assessments'][0]['notification_eligible']);self.assertFalse(self.query('SELECT * FROM labels'))
  source=TestClient(app).get('/api/scanner/results/'+api['assessments'][0]['result_id']);self.assertEqual(source.status_code,200);self.assertEqual(source.json()['result_json']['grades']['dl_grade'],'C');self.assertEqual(TestClient(app).get('/api/scanner/results/missing').status_code,404)

 def test_cascaded_pending_is_unknown_not_a_confirmed_waiting_signal(self):
  from web.services.scan_conditions import assessment
  r=self.result();r['grades'].update(lk_grade='待定',ty_grade='待定',dn_grade='待定')
  r['score_card']={'lk_result':{'pending':True,'reasoning':['平台无效，LK未独立评估']},'ty_result':{'pending':True,'reasoning':['LK待定，TY级联待定']},'dn_result':{'pending':True,'reasoning':['LK待定，DN级联待定']}}
  a=assessment(r,'daily_pool','source','task')
  for key in ('LK','TY','DN'):self.assertEqual(a['conditions'][key]['status'],'unknown');self.assertNotIn(key,a['waiting_items'])

 def test_condition_references_ignore_default_zero_but_preserve_observed_zero(self):
  from web.services.scan_conditions import assessment
  r=self.result();r['score_card']={'input_evidence':{'dataset':{'bars':[{'id':i} for i in range(100)]}},'dl_result':{'kline_count':90,'structure_start_idx':0,'structure_end_idx':89,'passed':True},'lk_result':{'pending':True},'ty_result':{'pending':True,'squeeze_length':0,'squeeze_start_idx':0,'squeeze_end_idx':0,'reasoning':['LK/SF待定，TY级联待定']}}
  a=assessment(r,'daily_pool','source','task');self.assertEqual(a['conditions']['TY']['bar_ids'],[]);self.assertEqual(a['conditions']['DL']['bar_ids'],[0,89])
  r['score_card']['lk_result']={'pending':False};r['score_card']['ty_result'].update(squeeze_length=2,squeeze_start_idx=0,squeeze_end_idx=1,reasoning=['独立观察2根小K，尚未形成'])
  r['score_card']['dn_result']={'pending':True,'trigger_idx':-1,'merged_count':0,'reasoning':['尚无突破']}
  a=assessment(r,'entry_review','source','task');self.assertEqual(a['conditions']['TY']['status'],'not_yet');self.assertEqual(a['conditions']['TY']['bar_ids'],[0,1]);self.assertEqual(a['conditions']['DN']['bar_ids'],[0,1]);self.assertEqual(a['conditions']['DN']['bar_reference_role'],'squeeze_context_not_trigger')
  r['score_card']['ty_result'].update(squeeze_length=4,squeeze_end_idx=3,pending=False,passed=True)
  self.assertEqual(assessment(r,'entry_review','source','task')['conditions']['TY']['bar_ids'],[0,3])
  r['score_card']['dl_result'].update(kline_count=0,structure_end_idx=0)
  self.assertEqual(assessment(r,'entry_review','source','task')['conditions']['DL']['bar_ids'],[])
