"""Isolated SQLite lifecycle and real preparation pipeline; no model HTTP."""
import copy,json,sys,sqlite3,subprocess,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase,main
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services import visual_jobs as jobs
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.scan_joint_m29.contract import sha
ROOT=Path(__file__).resolve().parents[1]
BASE=datetime(2026,10,6,23,4,2)
class Clock(datetime):
 @classmethod
 def now(cls,tz=None):return BASE if tz is None else BASE.astimezone(tz)

class VisualTests(WorkflowFixture,TestCase):
 def setUp(self):
  super().setUp();jobs._stopping.clear();config.CHARTS_DIR.mkdir()
  self.original=json.loads((ROOT/'tests/fixtures/p71-lifecycle/result.json').read_text())
  # A clearly synthetic image suffices for lifecycle binding; these tests do
  # not claim image/model quality or independently qualified market evidence.
  import io
  from PIL import Image
  image=io.BytesIO();Image.new('RGB',(32,32),'white').save(image,format='PNG');self.png=image.getvalue()
  self.patches=[patch('requests.Session.request',side_effect=AssertionError('P71 forbids real HTTP')),patch('web.services.market_clock.validate_analysis_time',return_value='live'),patch('web.services.market_clock.market_open',return_value=True)]
  for p in self.patches:p.start()
  self.setting('scan_model_enabled',1)
  with get_db() as c:c.execute("UPDATE stocks SET symbol='AAPL',monitoring_state='enabled' WHERE id='s'")
  self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
 def tearDown(self):
  self.manager.shutdown()
  for p in self.patches:p.stop()
  jobs._stopping.clear();super().tearDown()
 def query(self,sql,params=()):
  with get_db() as c:return [dict(r) for r in c.execute(sql,params)]
 def prepare(self,layer='focus'):
  with get_db() as c:
   c.execute("INSERT OR IGNORE INTO scan_focus VALUES('s','seed','2026-10-06T23:00:00','2026-10-06T21:30:00','2026-10-07T04:00:00','2026-10-06T23:00:00','synthetic scheduling context')")
   c.execute('INSERT OR REPLACE INTO scan_run_layers VALUES(?,?,?)',('run-'+layer,layer,'2026-10-06'))
   if layer=='daily':
    c.execute("INSERT OR IGNORE INTO scan_daily_batches VALUES('2026-10-06','now',1)")
    c.execute("INSERT OR IGNORE INTO scan_daily_targets(day,stock_id) VALUES('2026-10-06','s')")
  def backend(*args,**kw):
   result=copy.deepcopy(self.original);result['score_card']['scan_task_context']=kw['task_context'];return result
  with patch('web.services.analysis_tasks.datetime',Clock),patch('web.services.research_live.CompletedBarRuleBackend.analyze',side_effect=backend),patch('web.services.vision_backend.render_clean_png',return_value=self.png),patch('web.services.scan_model_transport.request_once',side_effect=AssertionError('data stage must not call model')):
   task=self.manager.submit(['s'],purpose='scan',scan_run_id='run-'+layer,start_worker=False)['task_ids'][0]
   self.manager.run_task(task)
  self.assertEqual(self.query('SELECT state FROM analysis_tasks WHERE id=?',(task,))[0]['state'],'completed')
  return self.query('SELECT * FROM visual_jobs ORDER BY rowid DESC')[0]
 def claimed(self):
  self.prepare();job=jobs.claim(BASE+timedelta(seconds=2));self.assertIsNotNone(job);return job
 def fused(self,job,input_sha='attempt-sha'):
  r=json.loads(self.query('SELECT result_json FROM scan_results WHERE id=?',(job['result_id'],))[0]['result_json'])
  r['score_card']['joint_judgement']['input_binding'].update(request_id=job['request_id'],task_id=job['parent_task_id'],input_sha256=input_sha)
  return r
 def test_data_stage_enqueues_without_model_and_model_disabled_keeps_pending(self):
  self.prepare('daily');self.assertEqual(len(self.query('SELECT * FROM visual_jobs')),1)
  self.setting('scan_model_enabled',0);self.assertTrue(jobs.sweep()['model_disabled'])
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'pending')
 def test_latest_unsent_slot_superseded_and_history_retained(self):
  old=self.prepare();new=self.prepare()
  self.assertNotEqual(old['id'],new['id']);self.assertEqual(self.query('SELECT state FROM visual_jobs WHERE id=?',(old['id'],))[0]['state'],'superseded')
  self.assertTrue(self.query("SELECT * FROM visual_job_events WHERE job_id=? AND state='superseded'",(old['id'],)))
 def test_parallel_claim_only_one(self):
  self.prepare()
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:jobs.claim(BASE+timedelta(seconds=2)),range(2)))
  self.assertEqual(sum(x is not None for x in results),1)
 def test_persisted_fairness_reserves_daily_after_two_focus_claims(self):
  daily=self.prepare('daily');self.prepare('focus')
  with get_db() as c:c.execute("INSERT OR REPLACE INTO visual_dispatch_meta VALUES('focus_streak',2)")
  self.assertEqual(jobs.claim(BASE+timedelta(seconds=2))['id'],daily['id'])
 def test_http_error_is_failed_even_when_fusion_retains_unknown_result(self):
  job=self.claimed();jobs.begin(job,'attempt-sha')
  jobs.finish(job,'http_error_response',self.fused(job),error='HTTP 503',now=BASE+timedelta(seconds=4))
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'failed')
  self.assertEqual(len(self.query('SELECT * FROM scan_results')),1)
 def test_stale_begin_finish_cannot_release_new_claim(self):
  old=self.claimed()
  with get_db() as c:
   c.execute("UPDATE visual_jobs SET owner_pid=2147483000 WHERE id=?",(old['id'],));jobs.recover(c)
  new=jobs.claim(BASE+timedelta(seconds=3));self.assertNotEqual(old['claim_token'],new['claim_token'])
  self.assertFalse(jobs.begin(old,'old'));self.assertTrue(jobs.begin(new,'new'))
  self.assertFalse(jobs.finish(old,'not_submitted'))
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'requesting')
 def test_restart_from_other_process_recovers_unsent(self):
  job=self.claimed()
  with get_db() as c:c.execute('UPDATE visual_jobs SET owner_pid=2147483000 WHERE id=?',(job['id'],))
  code="from web.database import get_db;from web.services.visual_jobs import recover\nwith get_db() as c:c.execute('BEGIN IMMEDIATE');recover(c)"
  env={**os.environ,'ZQ_DB_PATH':str(config.DB_PATH)}
  p=subprocess.run([str(ROOT/'venv/bin/python'),'-c',code],cwd=ROOT,env=env,capture_output=True,text=True,timeout=15)
  self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'pending')
 def test_pid_reuse_not_treated_as_same_owner(self):
  self.claimed()
  with get_db() as c:c.execute("UPDATE visual_jobs SET owner_birth='OTHER PROCESS BIRTH'");jobs.recover(c)
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'pending')
 def test_sent_crash_keeps_unknown_and_blocks_new_claim(self):
  job=self.claimed();jobs.begin(job,'x')
  with get_db() as c:c.execute('UPDATE visual_jobs SET owner_pid=2147483000');jobs.recover(c)
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'unknown_remote');self.assertIsNone(jobs.claim(BASE+timedelta(seconds=3)))
 def test_exact_completed_binding_and_focus_due_unchanged(self):
  job=self.claimed();jobs.begin(job,'attempt-sha');before=self.query('SELECT next_check_at FROM scan_focus')[0]['next_check_at'];stock_due=self.stock()['next_scan_at']
  wrong=self.fused(job);wrong['score_card']['joint_judgement']['input_binding']['request_id']='other'
  with self.assertRaises(ValueError):jobs.finish(job,'server_finished',wrong,now=BASE+timedelta(seconds=4))
  self.assertTrue(jobs.finish(job,'server_finished',self.fused(job),now=BASE+timedelta(seconds=4)))
  reviews=self.query('SELECT * FROM scan_results WHERE visual_job_id=?',(job['id'],));self.assertEqual(len(reviews),1)
  self.assertEqual(reviews[0]['data_result_id'],job['result_id']);self.assertEqual(reviews[0]['parent_task_id'],job['parent_task_id'])
  self.assertEqual(reviews[0]['request_id'],job['request_id']);self.assertEqual(reviews[0]['attempt_sha'],'attempt-sha')
  self.assertTrue(self.query('SELECT * FROM scan_results WHERE id=? AND task_id=?',(job['result_id'],job['parent_task_id'])))
  self.assertFalse(jobs.finish(job,'server_finished',self.fused(job),now=BASE+timedelta(seconds=5)))
  self.assertEqual(len(self.query('SELECT * FROM scan_results WHERE visual_job_id=?',(job['id'],))),1)
  self.assertEqual(self.query('SELECT next_check_at FROM scan_focus')[0]['next_check_at'],before);self.assertEqual(self.stock()['next_scan_at'],stock_due)
 def test_finish_after_new_data_is_history_not_current_coverage(self):
  job=self.claimed();jobs.begin(job,'attempt-sha');self.prepare()
  jobs.finish(job,'server_finished',self.fused(job),now=BASE+timedelta(seconds=4))
  self.assertEqual(self.query('SELECT state FROM visual_jobs WHERE id=?',(job['id'],))[0]['state'],'history_only')
  with get_db() as c:self.assertEqual(jobs.status(c)['current_counts'].get('completed',0),0)
 def test_stopped_source_finishes_only_as_history(self):
  job=self.claimed();jobs.begin(job,'attempt-sha')
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='paused' WHERE id='s'")
  jobs.finish(job,'server_finished',self.fused(job),now=BASE+timedelta(seconds=4))
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'history_only')
  self.assertEqual(len(self.query('SELECT * FROM scan_results')),1)
 def test_unknown_preparation_preserves_opportunity_and_blocks_outbox(self):
  job=self.prepare()
  with get_db() as c:
   c.execute("INSERT INTO opportunities(id,stock_id,symbol,market,direction,fingerprint,result_id,latest_result_id,created_at,last_seen_at,validity) VALUES('existing','s','AAPL','us','long','fingerprint',?,?,?,?,'active')",(job['result_id'],job['result_id'],BASE.isoformat(),BASE.isoformat()))
   c.execute("INSERT INTO notification_outbox(id,opportunity_id,next_attempt_at,created_at,state) VALUES('outbox','existing',?,?,'pending')",(BASE.isoformat(),BASE.isoformat()))
  self.prepare()
  row=self.query("SELECT * FROM opportunities WHERE id='existing'")[0]
  self.assertEqual(row['active'],1);self.assertEqual(row['validity'],'unknown')
  self.assertEqual(row['result_id'],job['result_id']);self.assertEqual(row['latest_result_id'],job['result_id'])
  self.assertEqual(self.query('SELECT state FROM notification_outbox')[0]['state'],'blocked')
 def test_finish_after_source_ttl_retains_expired_result(self):
  job=self.claimed();jobs.begin(job,'attempt-sha')
  jobs.finish(job,'server_finished',self.fused(job),now=BASE+timedelta(hours=1))
  row=self.query('SELECT state,result_json FROM visual_jobs')[0];self.assertEqual(row['state'],'expired');self.assertTrue(row['result_json'])
 def test_closed_ttl_distinct_and_configured(self):
  job=self.prepare('daily')
  with get_db() as c,patch('web.services.market_clock.market_open',return_value=False):
   self.assertEqual(jobs.freshness(c,job,BASE+timedelta(days=2)),(None,None))
  with get_db() as c,patch('web.services.market_clock.market_open',return_value=True):
   self.assertEqual(jobs.freshness(c,job,BASE+timedelta(days=2))[0],'refresh_required')
 def test_post_receive_exception_uses_bound_terminal_receipt(self):
  job=self.claimed()
  def completed_then_raises(result,public,out,png,cfg):
   request={'messages':[{'content':public}]};h=sha(request)
   for name,value in [('request.json',request),('request_manifest.json',{'request_sha256':h,'input_sha256':public['input_sha256']}),('request_identity.json',{'request_id':public['request_id'],'task_id':public['task_id'],'input_sha256':public['input_sha256'],'request_sha256':h}),('remote-completion.json',{'remote_completion_state':'server_finished','finish_reason':'stop','model_called':True})]:
    (out/name).write_text(json.dumps(value))
   raise ValueError('local fusion failed after remote finished')
  with self.assertLogs(jobs.logger,level='ERROR'):jobs.run_one(job,completed_then_raises)
  self.assertEqual(self.query('SELECT state,remote_state FROM visual_jobs')[0],{'state':'failed','remote_state':'server_finished'})
 def test_busy_known_not_sent_retained_and_unknown_does_not_release(self):
  job=self.claimed();jobs.begin(job,'x');jobs.finish(job,'not_submitted',error='busy',now=BASE+timedelta(seconds=3))
  row=self.query('SELECT state,retry_at FROM visual_jobs')[0];self.assertEqual(row['state'],'busy');self.assertTrue(row['retry_at'])
 def test_exact_refresh_task_avoids_repeated_submissions_and_failure_backoff(self):
  job=self.prepare()
  with get_db() as c:c.execute("UPDATE visual_jobs SET state='refresh_required'")
  original=self.manager.submit
  with patch('web.services.analysis_tasks.get_task_manager',return_value=self.manager),patch.object(self.manager,'submit',side_effect=lambda ids,**kw:original(ids,**kw,start_worker=False)) as submit:
   jobs.refresh_waiting();jobs.refresh_waiting();self.assertEqual(submit.call_count,1)
  row=self.query('SELECT * FROM visual_jobs')[0];self.assertTrue(row['refresh_task_id'])
  with get_db() as c:c.execute("UPDATE analysis_tasks SET state='failed' WHERE id=?",(row['refresh_task_id'],))
  jobs.refresh_waiting();row=self.query('SELECT * FROM visual_jobs')[0];self.assertEqual(row['state'],'refresh_required');self.assertTrue(row['retry_at']);self.assertEqual(row['refresh_failures'],1)
 def test_real_web_status_has_data_and_visual_counts(self):
  self.prepare()
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  from web.routes.scanner import router
  app=FastAPI();app.include_router(router);response=TestClient(app).get('/api/scanner/status')
  self.assertEqual(response.status_code,200);d=response.json();self.assertEqual(d['coverage']['ever_succeeded'],1);self.assertEqual(d['visual']['counts']['pending'],1)
 def test_daily_current_input_distinct_from_preserved_history(self):
  old=self.prepare('daily');new=self.prepare('daily')
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  from web.routes.scanner import router
  app=FastAPI();app.include_router(router);d=TestClient(app).get('/api/scanner/focus').json()
  self.assertEqual(len(d['current_daily_assessments']),1)
  self.assertEqual(d['current_daily_assessments'][0]['task_id'],new['parent_task_id'])
  self.assertEqual(d['historical_daily_assessments'][0]['task_id'],old['parent_task_id'])
  self.assertEqual(len(d['assessments']),2)
 def mark_parent_research(self,job):
  with get_db() as c:
   c.execute("INSERT OR REPLACE INTO scan_runs(id,source,started_at,total) VALUES(?,'research_manual','2026-10-06T23:00:00',1)",(job['run_id'],))
 def test_old_research_pending_job_kept_as_history_without_model_claim(self):
  job=self.prepare();self.mark_parent_research(job);before=self.stock()
  self.assertIsNone(jobs.claim(BASE+timedelta(seconds=2)))
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'history_only');self.assertEqual(self.stock(),before)
 def test_old_research_visual_completion_cannot_change_normal_cache_or_focus(self):
  job=self.claimed();jobs.begin(job,'attempt-sha');self.mark_parent_research(job)
  before=self.stock();focus=self.query('SELECT * FROM scan_focus');outbox=self.query('SELECT * FROM notification_outbox')
  self.assertTrue(jobs.finish(job,'server_finished',self.fused(job),now=BASE+timedelta(seconds=4)))
  self.assertEqual(self.stock(),before);self.assertEqual(self.query('SELECT * FROM scan_focus'),focus);self.assertEqual(self.query('SELECT * FROM notification_outbox'),outbox)
  self.assertEqual(self.query('SELECT state FROM visual_jobs')[0]['state'],'history_only')
  evidence=self.query('SELECT * FROM scan_results WHERE visual_job_id=?',(job['id'],));self.assertEqual(len(evidence),1);self.assertEqual(json.loads(evidence[0]['result_json'])['usage'],'research')

if __name__=='__main__':main()
