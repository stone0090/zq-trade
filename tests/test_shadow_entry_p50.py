"""P50 normal entry through real queue/freeze/shadow; captured HTTP fixture, no model."""
import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.routes.shadow_scans import router
from web.services import shadow_scans as shadow
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.scan_context import load
from web.services.intent_research import digest

class EntryTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();config.CHARTS_DIR.mkdir()
  from tests.test_source_receipts_m32 import ReceiptTests
  fixture=ReceiptTests();fixture.tmp=self.tmp
  receipt,public=fixture.fixture()
  bars=[dict(id=i,time=b['source_time'],bar_close=b['source_time'],**{k:b[k.lower()] for k in ('Open','High','Low','Close','Volume')}) for i,b in enumerate(public['bars'])]
  self.dataset={'symbol':'00700','market':'hk','period':'1h','bars':bars,'cutoff':bars[-1]['time'],'timezone':'Asia/Hong_Kong','bar_time_convention':'completed_bar_end_exchange_local'}
  self.base={'mode':'standard','direction':'long','market':'hk','last_price':bars[-1]['Close'],'last_data_time':bars[-1]['time'],'engine':'captured-fixture-no-new-network','grades':dict(dl_grade='S',pt_grade='A',lk_grade='A',sf_grade='1st',ty_grade='A',dn_grade='A'),'score_card':{'input_evidence':{'dataset':self.dataset,'sha256':digest(self.dataset)},'market_data_provenance':{'source_receipt':receipt}},'chart_path':None}
  with get_db() as c:c.execute("UPDATE stocks SET symbol='00700',market='hk',monitoring_state='enabled' WHERE id='s'")
  self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
  self.patches=[patch.object(config,'INTENT_RESEARCH_ENABLED',True),patch('web.services.analysis_tasks.get_task_manager',return_value=self.manager),patch.object(self.manager,'start'),patch('web.services.research_live.CompletedBarRuleBackend.analyze',side_effect=self.backend),patch('web.services.vision_backend.settings',return_value={'scan_model_enabled':'0'}),patch('requests.Session.post',side_effect=AssertionError('model/network forbidden')),patch('web.services.market_clock.validate_analysis_time',return_value='closed')]
  for p in self.patches:p.start()
  app=FastAPI();app.include_router(router);self.client=TestClient(app)
 def tearDown(self):
  self.client.close();self.manager.shutdown()
  for p in reversed(self.patches):p.stop()
  super().tearDown()
 def backend(self,*args,task_context=None,**kwargs):
  r=copy.deepcopy(self.base);r['score_card']['scan_task_context']=task_context
  from web.services.vision_backend import render_clean_png
  chart=config.CHARTS_DIR/'captured-parent.png';chart.write_bytes(render_clean_png(r,'00700'));r['chart_path']=str(chart)
  return r
 def body(self,stage='daily_pool',key='normal'):
  return dict(key=key,stock_id='s',strategy_modes=['standard','intent'],directions=['long'],setup_episode_id='p50-episode',evaluation_stage=stage,branch='key_level_breakout')
 def submit(self,body=None):
  response=self.client.post('/api/research/scans',json=body or self.body());self.assertEqual(response.status_code,202,response.text);return response.json()
 def finish(self,r):
  self.manager.run_task(r['standard_task_id']);response=self.client.get('/api/research/scans/'+r['id']);self.assertEqual(response.status_code,200);return response.json()
 def test_normal_both_stages_real_parent_binding_and_api(self):
  for stage in ('daily_pool','entry_review'):
   r=self.submit(self.body(stage,stage));self.assertEqual(r['state'],'pending')
   with get_db() as c:
    context=load(c,r['standard_task_id']);self.assertEqual(context['evaluation_stage'],stage)
    run=c.execute('SELECT source FROM scan_runs WHERE id=?',(context['scan_run_id'],)).fetchone();self.assertEqual(run[0],'research_manual')
   done=self.finish(r);self.assertEqual(done['state'],'completed',done);
   parent_api=self.client.get('/api/research/scans/'+r['id']+'/parent-input');self.assertEqual(parent_api.status_code,200);self.assertFalse(parent_api.json()['model_called']);
   self.assertEqual(len(done['tasks']),1)
   input_response=self.client.get('/api/research/scan-tasks/'+done['tasks'][0]['id']+'/input');self.assertEqual(input_response.status_code,200)
   payload=input_response.json()['input'];self.assertEqual(payload['parent_task_id'],r['standard_task_id']);self.assertEqual(payload['parent_scope_context'],context)
   self.assertEqual(payload['source_checks_at_freeze']['source'],'met');self.assertEqual(payload['missing_evidence'],[]);self.assertTrue(payload['model_input_ready'])
   self.assertFalse(payload['notification_eligible']);self.assertFalse(payload['task_context']['full_branch_engine_supported'])
   with get_db() as c:
    parent=c.execute('SELECT result_json FROM scan_results WHERE id=?',(payload['source_result_id'],)).fetchone();source=json.loads(parent[0]);joint=source['score_card']['joint_judgement'];self.assertEqual(joint['decision'],'UNKNOWN');self.assertEqual(joint['input_binding']['evaluation_stage'],stage)
    self.assertEqual(c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)
   folder=Path(joint['artifact_directory']);self.assertTrue(all((folder/n).is_file() for n in ('input.json','input.png','source_dataset.json','provenance.json','fusion.json')))
   self.assertFalse((folder/'request.json').exists())
   self.assertEqual(self.client.get('/api/research/scan-tasks/'+done['tasks'][0]['id']+'/model-chart').status_code,200)
 def test_queue_configuration_changes_do_not_change_scope(self):
  r=self.submit()
  with get_db() as c:
   old=load(c,r['standard_task_id']);c.execute("UPDATE settings SET value='unsupported-new-profile',updated_at='changed' WHERE key='scan_strategy_profile'")
  done=self.finish(r);self.assertEqual(done['state'],'completed',done)
  with get_db() as c:self.assertEqual(load(c,r['standard_task_id']),old)
  next_request=self.client.post('/api/research/scans',json=self.body(key='after-config'));self.assertEqual(next_request.status_code,422)
 def test_cancel_and_parent_failure_no_shadow_publication(self):
  for kind in ('cancel','failure'):
   r=self.submit(self.body(key=kind))
   if kind=='cancel':self.manager.cancel('s')
   else:
    with patch('web.services.research_live.CompletedBarRuleBackend.analyze',side_effect=ValueError('provider failure')):self.manager.run_task(r['standard_task_id'])
   done=self.client.get('/api/research/scans/'+r['id']).json();self.assertEqual(done['state'],'failed');self.assertEqual(done['tasks'],[])
 def test_completion_before_mapping_is_consumed(self):
  original=self.manager.submit
  def eager(*args,**kwargs):
   batch=original(*args,**kwargs);self.manager.run_task(batch['task_ids'][0]);return batch
  with patch.object(self.manager,'submit',side_effect=eager):r=self.submit()
  self.assertEqual(r['state'],'completed',r)
 def test_missing_layer_context_and_legacy_parent_refused(self):
  for kind in ('layer','context','legacy','missing-task'):
   r=self.submit(self.body(key=kind));tid=r['standard_task_id']
   with patch.object(shadow,'after_standard'):self.manager.run_task(tid)
   with get_db() as c:
    if kind=='layer':c.execute('DELETE FROM scan_run_layers WHERE run_id=(SELECT scan_run_id FROM analysis_tasks WHERE id=?)',(tid,))
    elif kind=='context':c.execute('DELETE FROM scan_task_contexts WHERE task_id=?',(tid,))
    elif kind=='legacy':c.execute('UPDATE analysis_tasks SET scan_run_id=NULL WHERE id=?',(tid,))
    else:c.execute('DELETE FROM analysis_tasks WHERE id=?',(tid,))
   done=self.client.get('/api/research/scans/'+r['id']).json();self.assertEqual(done['state'],'failed');self.assertEqual(done['tasks'],[])
 def test_parent_api_detects_dataset_file_tampering(self):
  r=self.finish(self.submit());url='/api/research/scans/'+r['id']+'/parent-input'
  received=self.client.get(url);self.assertEqual(received.status_code,200)
  path=Path(received.json()['artifact_directory'])/'source_dataset.json';v=json.loads(path.read_text());v['bars'][0]['Close']+=1;path.write_text(json.dumps(v))
  self.assertEqual(self.client.get(url).status_code,409)
 def test_missing_stage_and_idempotence(self):
  body=self.body();body.pop('evaluation_stage');self.assertEqual(self.client.post('/api/research/scans',json=body).status_code,422)
  r=self.submit();self.assertEqual(self.submit()['id'],r['id'])
  changed=self.body('entry_review');self.assertEqual(self.client.post('/api/research/scans',json=changed).status_code,422)
 def test_no_stock_cache_fallback_when_parent_source_missing(self):
  r=self.submit()
  with patch.object(shadow,'after_standard'):self.manager.run_task(r['standard_task_id'])
  with get_db() as c:
   row=c.execute('SELECT id,result_json FROM scan_results WHERE task_id=?',(r['standard_task_id'],)).fetchone();v=json.loads(row[1]);v['score_card'].pop('joint_judgement');c.execute('UPDATE scan_results SET result_json=? WHERE id=?',(json.dumps(v),row[0]))
  done=self.client.get('/api/research/scans/'+r['id']).json();self.assertEqual(done['state'],'failed');self.assertEqual(done['tasks'],[])

if __name__=='__main__':unittest.main()
