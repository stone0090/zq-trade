"""Actual P73 frozen input; synthetic manual ledger and clock, never GT or entry permission."""
import unittest,json,copy,shutil,os,hashlib,sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services.qualification import Store
from web.services.qualification_reader import resolve_public,for_result
from web.services.scan_evidence import fuse_scan
FIXTURE=Path(__file__).parent/'fixtures/p74-frozen'
class ReaderTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();config.CHARTS_DIR.mkdir();self.freeze=config.CHARTS_DIR/'original';shutil.copytree(FIXTURE,self.freeze)
  self.public=json.loads((self.freeze/'input.json').read_text());self.result=json.loads((FIXTURE/'result.json').read_text());self.result['chart_path']=str(self.freeze/'input.png');self.result['score_card']['joint_judgement']['artifact_directory']=str(self.freeze)
  self.cutoff=datetime.fromisoformat(self.public['decision_cutoff']);self.clock=[self.cutoff-timedelta(minutes=10)]
  self.ledger=Path(self.tmp.name)/'qualification.db';self.env=patch.dict(os.environ,{'ZQ_QUALIFICATION_ENABLED':'1','ZQ_QUALIFICATION_DB':str(self.ledger),'ZQ_QUALIFICATION_ARTIFACT_ROOT':str(config.CHARTS_DIR)});self.env.start()
  self.http=patch('requests.Session.request',side_effect=AssertionError('P74 no real HTTP'));self.http.start()
  self.store=Store(self.ledger,config.DB_PATH,config.CHARTS_DIR,clock=lambda:self.clock[0])
  with get_db() as c:
   c.execute("UPDATE stocks SET symbol='000009',market='cn',monitoring_state='enabled',analysis_task_id=? WHERE id='s'",(self.public['task_id'],))
   c.execute("INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,state,created_at) VALUES(?,'offline','s','000009','completed',?)",(self.public['task_id'],self.cutoff.isoformat()))
   c.execute("INSERT INTO scan_results(id,stock_id,task_id,symbol,market,classification,data_time,price,engine,schema_version,result_json,created_at) VALUES('result','s',?,'000009','cn','none',?,7,'vision-rules-v1',1,?,?)",(self.public['task_id'],self.result['last_data_time'],json.dumps(self.result),self.cutoff.isoformat()))
 def tearDown(self):self.env.stop();self.http.stop();super().tearDown()
 def add_review(self):
  p={'version':'P74-offline-test-only','owner':'engineering test','authority':'personal_policy','source':'synthetic ledger, not teacher GT','note':'P74 test only','valid_from':(self.cutoff-timedelta(hours=1)).isoformat(),'expires_at':(self.cutoff+timedelta(days=3)).isoformat(),'markets':['cn'],'directions':['long'],'mode':'standard','branch':'ordinary','candidate_policy':{'purpose':'watch_only','note':'test watch policy only'},'risk_policy':{'budget':100,'currency':'CNY','quantity_step':100,'quantity_unit':'share','multiplier':1,'cost_requirement':'explicit test','source':'test'},'fundamental_policy':{'required_facts':['test_fact'],'note':'personal test only'}}
  self.policy=self.store.policy(p);self.clock[0]=self.cutoff+timedelta(minutes=1);ref=self.store.register('result');binding=self.store.get(ref)['body']['binding']
  self.review_body={'result_ref':ref,'policy_ref':self.policy,'binding':binding,'reviewer':'P74 test reviewer','source':'synthetic ledger','note':'not GT or approval','facts_as_of':self.cutoff.isoformat(),'expires_at':(self.cutoff+timedelta(days=2)).isoformat(),'risk':{'entry':7,'initial_stop':6.9,'quantity':100,'multiplier':1,'fx':1,'cost_total':1,'source':'test','cost_source':'test','fx_source':'test','price_currency':'CNY','budget_currency':'CNY'},'fundamentals':{'conclusion':'approved','source':'synthetic test only','note':'no independent fundamentals verification','snapshot_sha256':'a'*64,'facts':{'test_fact':'offline test fact'}},'model_review':{k:{'state':'reviewed','note':'engineering test only','bar_ids':['b0']} for k in ('DL','PT','LK','SF','TY','DN')}}
  self.review=self.store.review(self.review_body)
 def resolve(self,**kwargs):return resolve_public(self.public,now=self.cutoff+timedelta(minutes=2),**kwargs)
 def test_valid_review_readonly_and_global_policy_unknown(self):
  self.add_review();before=self.ledger.read_bytes();source=json.dumps(self.result);out=self.resolve()
  self.assertEqual(out['checks']['candidate_policy'],'met');self.assertEqual(out['checks']['model_evidence_review'],'unknown');self.assertTrue(out['manual_review_read']);self.assertFalse(out['model_output_present']);self.assertEqual(out['checks']['policy'],'unknown');self.assertTrue(out['post_cutoff_review']);self.assertFalse(out['historical_entry_authorized']);self.assertFalse(out['notification_eligible']);self.assertEqual(self.ledger.read_bytes(),before)
  self.assertEqual(source,json.dumps(self.result))
 def test_normal_fusion_reads_exact_review_without_modifying_source(self):
  self.add_review();before=(self.freeze/'input.json').read_bytes();outdir=config.CHARTS_DIR/'new-fusion';outdir.mkdir()
  with patch('web.services.qualification_reader.datetime',wraps=datetime) as clock:
   clock.now.return_value=self.cutoff+timedelta(minutes=2)
   out=fuse_scan(self.result,self.public,None,outdir,error='offline_no_model')
  checks=out['score_card']['joint_judgement']['adapter_checks'];self.assertEqual(checks['candidate_policy'],'met');self.assertEqual(checks['model_evidence_review'],'unknown');self.assertEqual(checks['policy'],'unknown');self.assertEqual(out['score_card']['joint_judgement']['decision'],'UNKNOWN');self.assertEqual((self.freeze/'input.json').read_bytes(),before)
  self.assertIn('saved personal policy',out['score_card']['joint_judgement']['policy_context']['personal_policy'])
  with get_db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0);self.assertEqual(c.execute('SELECT COUNT(*) FROM scan_focus').fetchone()[0],0)
 def test_append_fused_result_does_not_auto_migrate_old_review(self):
  self.add_review();outdir=config.CHARTS_DIR/'fused';outdir.mkdir();fused=fuse_scan(self.result,self.public,None,outdir,error='offline_no_model')
  # The appended result freezes the same original input for this focused
  # publication test, but has a new result identity and no registered review.
  shutil.copy2(self.freeze/'input.json',outdir/'input.json');shutil.copy2(self.freeze/'input.png',outdir/'input.png')
  with get_db() as c:c.execute("INSERT INTO scan_results(id,stock_id,task_id,symbol,market,classification,data_time,price,engine,schema_version,result_json,created_at,parent_task_id) SELECT 'new','s','visual:new:request',symbol,market,classification,data_time,price,engine,schema_version,?,?,task_id FROM scan_results WHERE id='result'",(json.dumps(fused),(self.cutoff+timedelta(minutes=1)).isoformat()))
  self.assertEqual(self.resolve()['checks']['model_evidence_review'],'unknown')
  self.assertEqual(for_result('new')['proof']['checks']['candidate_policy'],'unknown')
 def test_revoke_and_expire_invalidate(self):
  self.add_review();self.store.revoke(self.review,'test revoke');self.assertEqual(self.resolve()['checks']['candidate_policy'],'unknown')
  out=resolve_public(self.public,now=self.cutoff+timedelta(days=4));self.assertEqual(out['checks']['model_evidence_review'],'unknown')
 def test_new_task_invalidates_old_review(self):
  self.add_review()
  with get_db() as c:c.execute("UPDATE stocks SET analysis_task_id='new-task' WHERE id='s'")
  self.assertEqual(self.resolve()['checks']['candidate_policy'],'unknown')
 def test_policy_revoked_cannot_contribute(self):
  self.add_review();self.store.revoke(self.policy,'test policy revoked');self.assertEqual(self.resolve()['checks']['candidate_policy'],'unknown')
 def test_expired_without_revocation_is_unknown(self):
  self.add_review();out=resolve_public(self.public,now=self.cutoff+timedelta(days=4))
  self.assertTrue(all(v=='unknown' for v in out['checks'].values()))
 def test_late_received_policy_cannot_be_backdated(self):
  self.clock[0]=self.cutoff+timedelta(seconds=1);self.add_review();out=self.resolve()
  self.assertTrue(all(v=='unknown' for v in out['checks'].values()))
 def test_stopped_stock_invalidates_review(self):
  self.add_review()
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='paused' WHERE id='s'")
  self.assertEqual(self.resolve()['checks']['model_evidence_review'],'unknown')
 def test_new_result_same_task_invalidates_old_input_review(self):
  self.add_review()
  with get_db() as c:c.execute("INSERT INTO scan_results(id,stock_id,task_id,symbol,market,classification,data_time,price,engine,schema_version,result_json,created_at,parent_task_id) SELECT 'new','s','visual:new:request',symbol,market,classification,data_time,price,engine,schema_version,result_json,?,task_id FROM scan_results WHERE id='result'",((self.cutoff+timedelta(minutes=1)).isoformat(),))
  self.assertEqual(self.resolve()['checks']['candidate_policy'],'unknown')
 def test_binding_mismatch_each_field(self):
  self.add_review()
  for key in ('task_id','request_id','input_sha256','image_sha256','evaluation_stage','branch','decision_cutoff'):
   p=copy.deepcopy(self.public);p[key]='different';out=resolve_public(p,now=self.cutoff+timedelta(minutes=2));self.assertEqual(out['checks']['candidate_policy'],'unknown',key)
 def test_corrupt_review_binding_cannot_contribute(self):
  self.add_review();bad=copy.deepcopy(self.review_body);bad['binding']['image_sha256']='wrong';self.store.append('review',bad)
  self.assertEqual(self.resolve()['checks']['model_evidence_review'],'unknown')
 def test_verified_flag_in_manual_record_cannot_certify_capability(self):
  self.add_review();body=copy.deepcopy(self.review_body);body['capability']={'state':'verified'};body['verified']=True;self.store.append('review',body)
  out=self.resolve();self.assertEqual(out['checks']['policy'],'unknown');self.assertFalse(out['notification_eligible'])
 def test_schema_read_failure_clears_partial_success_checks(self):
  self.add_review();original=Path.read_text
  def read(path,*args,**kw):
   if path.name=='model_output.schema.json':raise OSError('P74 injected unreadable schema')
   return original(path,*args,**kw)
  with patch.object(Path,'read_text',read):out=self.resolve()
  self.assertTrue(all(v=='unknown' for v in out['checks'].values()))
  self.assertTrue(any('unreadable schema' in x for x in out['issues']))
 def test_tampered_source_image_invalidates(self):
  self.add_review();(self.freeze/'input.png').write_bytes(b'tampered');self.assertEqual(self.resolve()['checks']['candidate_policy'],'unknown')
 def test_disabled_or_missing_ledger_read_does_not_create_file(self):
  with patch.dict(os.environ,{'ZQ_QUALIFICATION_DB':str(Path(self.tmp.name)/'missing.db')}):
   self.assertEqual(self.resolve()['checks']['policy'],'unknown');self.assertFalse((Path(self.tmp.name)/'missing.db').exists())
 def test_normal_api_reads_review_and_displays_policy_gap(self):
  self.add_review()
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  from web.routes.qualification import router
  app=FastAPI();app.include_router(router)
  with patch('web.services.qualification_reader.datetime',wraps=datetime) as clock:
   clock.now.return_value=self.cutoff+timedelta(minutes=2)
   response=TestClient(app).get('/api/qualification/result/result')
  self.assertEqual(response.status_code,200)
  gates={x['key']:x['state'] for x in response.json()['gates']};self.assertEqual(gates['candidate_policy'],'met');self.assertEqual(gates['policy'],'unknown')
 def test_visual_result_registration_uses_parent_task(self):
  with get_db() as c:c.execute("UPDATE scan_results SET parent_task_id=task_id,task_id='visual:job:request' WHERE id='result'")
  self.assertTrue(self.store.register('result'))
if __name__=='__main__':unittest.main()
