"""P83 engineering counterexamples only; frozen synthetic inputs, isolated DB, no model/GT."""
import sys,unittest,copy,dataclasses,json,hashlib,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from test_release_evidence import result
from test_workflow_fixes import WorkflowFixture
from core.release_evidence import release_review
from core.decision import decision_for_result
from web.services.scan_conditions import assessment
from web.services.two_layer_scan import record
from web.database import get_db
from web import config
from unittest.mock import patch

def case(sf='1st',phase=True):
 r=result(sf);r['score_card']['sf_result']={'passed':True,'reasoning':['工程冻结输入，非教师GT']}
 if not phase:r['score_card'].pop('release_phase_evidence')
 return r

class GuardTests(unittest.TestCase):
 def test_empty_first_is_not_a_universal_veto_or_no_release_proof(self):
  r=case(phase=False);r['score_card']['sf_result']['reasoning']=['旧算法无明显释放声明，非独立证据']
  self.assertEqual(release_review(r['score_card'],'1st')['status'],'not_required')
  self.assertTrue(decision_for_result(r)['alert']['eligible'])
  self.assertEqual(assessment(r,'daily_pool','r','t')['conditions']['SF']['status'],'met')
 def test_reset_missing_or_wrong_frozen_input_blocks_grade_first(self):
  for mutate in (lambda p:p.update(input_sha256='old'),lambda p:p.pop('post_release_structure')):
   r=case();p=r['score_card']['release_phase_evidence'];p['reset_required']=True;mutate(p)
   d=decision_for_result(r);a=assessment(r,'daily_pool','r','t')
   self.assertFalse(any(d['alert']['eligibility'].values()));self.assertEqual(a['conditions']['SF']['status'],'unknown')
 def test_verified_release_interval_alone_is_not_verified_current_phase(self):
  r=case();self.assertEqual(release_review(r['score_card'],'1st')['status'],'unverified');self.assertFalse(decision_for_result(r)['alert']['eligible'])
  p=r['score_card']['release_phase_evidence'];p['current_phase_review']={'status':'verified','phase':'1st','input_sha256':p['input_sha256'],'reviewer':'isolated-human','source_ref':'synthetic-explicit-phase-review'}
  self.assertEqual(release_review(r['score_card'],'1st')['status'],'verified')
  p['current_phase_review']['input_sha256']='older-input';self.assertEqual(release_review(r['score_card'],'1st')['status'],'unverified')
 def test_explicit_bound_no_release_claim_is_not_a_universal_veto(self):
  r=case(phase=False);c=r['score_card'];c['dl_result']={'structure_start_idx':0,'structure_end_idx':147}
  c['release_phase_evidence']={'input_sha256':c['input_evidence']['sha256'],'no_release':{'status':'verified','start_bar':0,'end_bar':147,'source_ref':'synthetic-human-absence-claim','reviewer':'isolated-human'}}
  self.assertEqual(release_review(c,'1st')['status'],'verified');self.assertTrue(decision_for_result(r)['alert']['eligible'])
  c['release_phase_evidence']['no_release']['end_bar']=146;self.assertEqual(release_review(c,'1st')['status'],'unverified')
 def test_rejected_pending_revoked_first_cannot_reuse_verified_intervals(self):
  for state in ('rejected','pending','revoked'):
   r=case();p=r['score_card']['release_phase_evidence'];p.update(review_state=state,human_review={'reviewer':'isolated-review','source_ref':'synthetic-proof'})
   d=decision_for_result(r);a=assessment(r,'daily_pool','r','t');self.assertFalse(any(d['alert']['eligibility'].values()))
   self.assertEqual(a['conditions']['SF']['status'],'not_met' if state=='rejected' else 'unknown')
 def test_third_is_not_current_first_and_reset_can_be_verified_later(self):
  r=case('3rd');r['score_card']['release_phase_evidence']['reset_required']=True
  self.assertFalse(decision_for_result(r)['alert']['eligible'])
  r['grades']['sf_grade']='1st';self.assertEqual(release_review(r['score_card'],'1st')['status'],'verified');self.assertTrue(decision_for_result(r)['alert']['eligible'])
 def test_second_adjustment_missing_is_waiting_verified_is_display_met_only(self):
  r=case('2nd');r['score_card']['release_phase_evidence'].pop('adjustment')
  a=assessment(r,'daily_pool','r','t');self.assertEqual(a['conditions']['SF']['status'],'not_yet');self.assertEqual(a['release_adjustment']['status'],'unknown')
  r=case('2nd');a=assessment(r,'daily_pool','r','t');self.assertEqual(a['conditions']['SF']['status'],'met');self.assertFalse(decision_for_result(r)['alert']['eligible'])
 def test_joint_watch_cannot_hide_release_rejection_or_old_input(self):
  for state in ('rejected','revoked'):
   r=case();r['score_card']['release_phase_evidence'].update(review_state=state,human_review={'reviewer':'isolated-review','source_ref':'synthetic-proof'})
   joint={'decision':'WATCH_CANDIDATE','input_binding':{'task_id':'t','evaluation_stage':'daily_pool'},'original_answer':{'evidence':{'SF':{'status':'met'}}}}
   r['score_card']['joint_judgement']=joint;original=copy.deepcopy(joint);a=assessment(r,'daily_pool','r','t')
   self.assertEqual(a['state'],'REJECT' if state=='rejected' else 'UNKNOWN');self.assertNotEqual(a['conditions']['SF']['status'],'met');self.assertEqual(joint,original)
   if state=='rejected':self.assertEqual(decision_for_result(r)['analysis']['recommendation'],'不做')
 def test_joint_watch_cannot_overrule_current_third_grade_even_if_interval_verified(self):
  r=case('3rd');r['score_card']['joint_judgement']={'decision':'WATCH_CANDIDATE','input_binding':{'task_id':'t','evaluation_stage':'daily_pool'},'original_answer':{'evidence':{'SF':{'status':'met'}}}}
  a=assessment(r,'daily_pool','r','t');self.assertEqual(a['conditions']['SF']['status'],'not_met');self.assertEqual(a['state'],'REJECT')
 def test_far_PT_actual_algorithm_keeps_grade_but_requests_evidence(self):
  import numpy as np,pandas as pd
  from core.analyzer.release import analyze_release
  from core.types import StructureResult,PlatformResult
  x=np.linspace(100,106,110);df=pd.DataFrame({'Open':x,'Close':x,'High':x+.2,'Low':x-.2,'Volume':100})
  sf=analyze_release(df,StructureResult(kline_count=110,structure_start_idx=0,structure_end_idx=109),direction='bullish',platform=PlatformResult(resistance_zone_high=120))
  self.assertEqual(str(sf.score),'1st');self.assertTrue(sf.passed);self.assertTrue(sf.release_evidence_required)
  r=case(phase=False);r['score_card']['sf_result']=dataclasses.asdict(sf)
  bars=[{'id':i,'time':str(t),'Open':float(x[i]),'High':float(x[i]+.2),'Low':float(x[i]-.2),'Close':float(x[i]),'Volume':100.} for i,t in enumerate(pd.date_range('2026-09-01',periods=110,freq='h'))]
  dataset={'symbol':'AAPL','market':'us','period':'1h','bars':bars,'cutoff':bars[-1]['time']}
  digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  r['score_card']['input_evidence']={'dataset':dataset,'sha256':digest};r['score_card']['dl_result']={'structure_start_idx':0,'structure_end_idx':109}
  self.assertFalse(decision_for_result(r)['alert']['eligible']);self.assertEqual(assessment(r,'daily_pool','r','t')['conditions']['SF']['status'],'unknown')

class PoolTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp()
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
 def test_new_input_cannot_erase_old_rejection_but_fresh_explicit_review_clears_it(self):
  from web.services.analysis_tasks import AnalysisTaskManager
  old=case();old['score_card']['release_phase_evidence'].update(review_state='rejected',human_review={'reviewer':'isolated-human','source_ref':'synthetic-old-rejection'})
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled',sf_grade='1st',score_card_json=?,kline_end_time=? WHERE id='s'",(json.dumps(old['score_card']),old['last_data_time']))
  raw=case(phase=False);dataset=raw['score_card']['input_evidence']['dataset'];dataset['bars'][-1]['Close']=100.1
  digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest();raw['score_card']['input_evidence']['sha256']=digest
  config.CHARTS_DIR.mkdir(parents=True,exist_ok=True);chart=config.CHARTS_DIR/'synthetic-p83.png';chart.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nQAAAABJRU5ErkJggg=='));raw['chart_path']=str(chart)
  manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:copy.deepcopy(raw))
  try:
   with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
    b=manager.submit(['s'],start_worker=False);manager.run_task(b['task_ids'][0])
    card=json.loads(self.stock()['score_card_json']);self.assertTrue(card['sf_result']['release_evidence_required']);self.assertEqual(self.stock()['position_size'],'等待');self.assertNotIn('release',card['release_phase_evidence'])
    raw['score_card']['release_phase_evidence']={'input_sha256':digest,'no_release':{'status':'verified','start_bar':50,'end_bar':147,'reviewer':'isolated-human','source_ref':'synthetic-current-absence-claim'}}
    b=manager.submit(['s'],start_worker=False);manager.run_task(b['task_ids'][0]);self.assertEqual(self.stock()['status'],'completed',self.stock()['error_message']);self.assertEqual(self.stock()['position_size'],'1R')
  finally:manager.shutdown()
 def test_daily_known_reset_first_and_joint_watch_cannot_enter_focus(self):
  for joint in (False,True):
   with get_db() as c:
    c.execute("INSERT OR IGNORE INTO scan_runs(id,source,started_at,total) VALUES('p83','manual','2026-10-07',1)")
    c.execute("INSERT OR IGNORE INTO scan_run_layers VALUES('p83','daily','2026-10-07')")
    c.execute("INSERT OR IGNORE INTO scan_daily_targets VALUES('2026-10-07','s','pending',NULL,NULL,NULL,0)")
    c.execute("INSERT OR REPLACE INTO scan_focus VALUES('s','old','2026-10-07','2000-01-01','2099-01-01','2000-01-01','synthetic preexisting candidate')")
    r=case();r['score_card']['release_phase_evidence'].update(reset_required=True,input_sha256='old')
    if joint:r['score_card']['joint_judgement']={'decision':'WATCH_CANDIDATE','input_binding':{'task_id':'t','evaluation_stage':'daily_pool'},'original_answer':{'evidence':{'SF':{'status':'met'}}}}
    record(c,{'id':'t','stock_id':'s','scan_run_id':'p83'},'synthetic-r',r,'2026-10-07T03:00:00')
    self.assertEqual(c.execute('select count(*) from scan_focus').fetchone()[0],0)
    self.assertEqual(c.execute('select state from scan_daily_targets').fetchone()[0],'completed')
    self.assertEqual(c.execute('select count(*) from notification_outbox').fetchone()[0],0)
 def test_blocked_daily_still_binds_target_session_for_pending_visual_job(self):
  from web.services.visual_jobs import enqueue
  with get_db() as c:
   c.execute("INSERT INTO scan_runs(id,source,started_at,total) VALUES('p87','manual','2026-10-07',1)")
   c.execute("INSERT INTO scan_run_layers VALUES('p87','daily','2026-10-07')")
   c.execute("INSERT INTO scan_daily_targets VALUES('2026-10-07','s','failed',NULL,NULL,'old target_session error',4)")
   r=case();r['last_data_time']='2026-10-06 15:30:00'
   r['score_card']['release_phase_evidence'].update(reset_required=True,input_sha256='old')
   r['score_card']['scan_task_context']=dict(mode='standard',direction='long',branch='ordinary',profile='standard-long-ordinary-v1',rule_version='synthetic-p87')
   r['score_card']['joint_judgement']={'decision':'UNKNOWN','input_binding':{'task_id':'p87-task','evaluation_stage':'daily_pool'},'issues':['visual_review_pending'],'artifact_directory':'isolated-synthetic-p87'}
   task={'id':'p87-task','stock_id':'s','scan_run_id':'p87','created_at':'2026-10-07T03:00:00'}
   record(c,task,'p87-result',r,'2026-10-07T03:01:00')
   enqueue(c,task,'p87-result',r,'2026-10-07T03:01:00')
   a=json.loads(c.execute('SELECT assessment_json FROM scan_condition_states WHERE task_id=?',('p87-task',)).fetchone()[0])
   self.assertIn('target_session',a)
   self.assertLess(a['target_session']['valid_from'],a['target_session']['valid_until'])
   self.assertEqual(c.execute('SELECT state FROM visual_jobs').fetchone()[0],'pending')
   self.assertEqual(c.execute('SELECT state,failures,error FROM scan_daily_targets').fetchone()[:],('completed',0,None))
   self.assertEqual(c.execute('SELECT count(*) FROM scan_focus').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT count(*) FROM notification_outbox').fetchone()[0],0)
 def test_failed_instrument_filter_reads_latest_daily_failure_without_erasing_old_result(self):
  from web.routes.scanner import instruments
  with get_db() as c:
   c.execute("INSERT INTO scan_daily_batches(day,created_at,total) VALUES('2026-10-07','2026-10-07',1)")
   c.execute("INSERT INTO scan_daily_targets VALUES('2026-10-07','s','failed',NULL,NULL,'source timeout',4)")
  out=instruments(errors=True,page=1,page_size=20)
  self.assertEqual(out['total'],1)
  self.assertEqual(out['items'][0]['scan_error'],'source timeout')
  self.assertEqual(out['items'][0]['status'],'completed')
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='completed',error=NULL,failures=0")
  self.assertEqual(instruments(errors=True,page=1,page_size=20)['total'],0)
 def test_focus_known_rejection_removes_old_candidate(self):
  with get_db() as c:
   c.execute("INSERT INTO scan_runs(id,source,started_at,total) VALUES('p83','manual','2026-10-07',1)")
   c.execute("INSERT INTO scan_run_layers VALUES('p83','focus',NULL)")
   c.execute("INSERT INTO scan_focus VALUES('s','old','2026-10-07','2000-01-01','2099-01-01','2000-01-01','synthetic')")
   r=case();r['score_card']['release_phase_evidence'].update(review_state='rejected',human_review={'reviewer':'isolated-review','source_ref':'synthetic-proof'})
   record(c,{'id':'t','stock_id':'s','scan_run_id':'p83'},'synthetic-r',r,'2026-10-07T03:00:00');self.assertEqual(c.execute('select count(*) from scan_focus').fetchone()[0],0)

if __name__=='__main__':unittest.main()
