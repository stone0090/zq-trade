"""M30 engineering checks; no model calls, source qualification or teacher GT."""
import copy,json,tempfile,unittest
from pathlib import Path
from web.services.scan_evidence import freeze_scan,fuse_scan,BINDINGS
from web.services.scan_joint_m29.contract import sha
from web.services.scan_conditions import assessment

class EvidenceTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
 def result(self):
  bars=[dict(id=i,time=f'2026-01-02T{i//60:02d}:{i%60:02d}:00',Open=10.,High=12.,Low=9.,Close=11.,Volume=100.) for i in range(104)]
  data={'symbol':'TEST','period':'1h','bars':bars}
  return {'symbol':'TEST','market':'us','mode':'standard','direction':'long','last_price':11,'last_data_time':bars[-1]['time'],'grades':dict(dl_grade='S',pt_grade='A',lk_grade='A',sf_grade='1st',ty_grade='A',dn_grade='A'),'score_card':{'input_evidence':{'dataset':data,'sha256':sha(data)}}}
 def bundle(self):
  r=self.result();p,d=freeze_scan(r,b'engineering png placeholder',self.tmp.name,task_id='task1',stage='daily_pool',branch='ordinary')
  a={k:p[k] for k in BINDINGS};a.update(grades=dict(DL='S',PT='A-',LK='B',SF='1st',TY='A',DN='A'),evidence={k:dict(status='met',bar_ids=['b89'],reason='engineering fixture') for k in ('DL','PT','LK','SF','TY','DN')},segments=dict(structure=['b0','b89'],squeeze=['b86','b89'],momentum_observation=['b90','b93'],momentum_confirmation=['b91','b92','b93']))
  return r,p,a,d
 def test_full_freeze_and_grade_preservation(self):
  r,p,a,d=self.bundle();o=fuse_scan(r,p,a,d);j=o['score_card']['joint_judgement']
  self.assertEqual(len(json.loads((d/'input.json').read_text())['bars']),104)
  self.assertEqual(j['original_grades']['PT'],'A-');self.assertEqual(j['original_grades']['LK'],'B')
  self.assertEqual(j['facts']['confirmation_count'],3);self.assertEqual(j['facts']['observation_count'],4)
  self.assertEqual(o['grades'],r['grades']);self.assertFalse(o['decision']['alert']['eligible'])
  self.assertEqual(j['decision'],'UNKNOWN');self.assertIn('model_evidence_review',j['unknown'])
 def test_display_chart_is_not_model_input(self):
  r,p,a,d=self.bundle();r['chart_path']=str(Path(self.tmp.name)/'annotated.png')
  o=fuse_scan(r,p,a,d)
  self.assertEqual(o['chart_path'],r['chart_path'])
  self.assertEqual((d/'input.png').read_bytes(),b'engineering png placeholder')
 def test_bad_binding_and_future_reference(self):
  for kind in ('binding','reference'):
   r,p,a,d=self.bundle()
   if kind=='binding':a['task_id']='other'
   else:a['evidence']['PT']['bar_ids']=['b999']
   j=fuse_scan(r,p,a,d)['score_card']['joint_judgement'];self.assertEqual(j['decision'],'UNKNOWN');self.assertTrue(j['issues'])
 def test_failed_response_keeps_input_and_error(self):
  r,p,a,d=self.bundle();o=fuse_scan(r,p,None,d,error='model_response_failure:ValueError')
  self.assertEqual(o['score_card']['joint_judgement']['decision'],'UNKNOWN');self.assertTrue((d/'input.json').is_file())
  self.assertEqual(o['score_card']['joint_judgement']['issues'][-1]['owner'],'runtime')
 def test_persistence_stage_and_task_binding(self):
  r,p,a,d=self.bundle();o=fuse_scan(r,p,a,d)
  for stage,task in [('entry_review','task1'),('daily_pool','other')]:
   v=assessment(o,stage,'result1',task);self.assertEqual(v['state'],'UNKNOWN');self.assertIn('persistence_binding_mismatch',v['unknown_items'])
 def test_input_hash_tamper_rejected(self):
  r=self.result();r['score_card']['input_evidence']['dataset']['bars'][0]['Close']=10.
  with self.assertRaises(ValueError):freeze_scan(r,b'png',self.tmp.name,task_id='task',stage='daily_pool',branch='ordinary')
 def test_unknown_direction_or_mode_cannot_be_guessed(self):
  for key in ('mode','direction'):
   r=self.result();del r[key]
   with self.assertRaises(ValueError):freeze_scan(r,b'png',self.tmp.name,task_id='task',stage='daily_pool',branch='ordinary')
 def test_runtime_failure_retains_request_response_and_binding(self):
  from unittest.mock import patch,MagicMock
  from web.services.vision_backend import analyze_two_layer
  r=self.result();session=MagicMock();response=session.__enter__.return_value.post.return_value
  response.status_code=200;response.text='{"choices":[{"message":{"content":null}}]}'
  response.json.return_value={'choices':[{'message':{'content':None}}]}
  response.iter_content.return_value=[b'{"choices":[{"message":{"content":null},"finish_reason":"stop"}]}']
  metrics=session.__enter__.return_value.get.return_value;metrics.status_code=200;metrics.json.return_value={'summary':{'in_flight':0},'server':{'request_queue_depth':0}}
  import os
  with patch.dict(os.environ,{'ZQ_SCAN_MODEL_GATE_DIR':str(Path(self.tmp.name)/'gates')}),patch('web.services.research_live.CompletedBarRuleBackend.analyze',return_value=r),patch('web.services.vision_backend.settings',return_value={'scan_model_enabled':'1','scan_model_base_url':'http://localhost:18083/v1','scan_model_name':'engineering-stub'}),patch('requests.Session',return_value=session):
   o=analyze_two_layer('TEST',None,self.tmp.name,task_id='bound-task',stage='daily_pool',branch='ordinary')
  j=o['score_card']['joint_judgement'];d=Path(j['artifact_directory'])
  self.assertEqual(j['decision'],'UNKNOWN');self.assertFalse(o['decision']['alert']['eligible'])
  self.assertEqual(j['input_binding']['task_id'],'bound-task')
  self.assertTrue(all((d/name).exists() for name in ('request.json','request_manifest.json','response.json','failure.json','source_dataset.json')))
  request=json.loads((d/'request.json').read_text());text=request['messages'][1]['content'][0]['text']
  self.assertEqual(len(json.loads(text)['bars']),104);self.assertNotIn('rule_grades',text)

from tests.test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web.services.two_layer_scan import migrate,record
class PoolStateTests(WorkflowFixture,unittest.TestCase):
 def test_joint_unknown_wait_and_reject_have_different_pool_effects(self):
  from datetime import datetime
  from zoneinfo import ZoneInfo
  from web.services.market_clock import calendar
  cal=calendar('us',2026);day=cal.next_session(cal.date_to_session('2026-03-09'))
  start=cal.session_open(day).to_pydatetime().astimezone().replace(tzinfo=None).isoformat();end=cal.session_close(day).to_pydatetime().astimezone().replace(tzinfo=None).isoformat()
  for state,remaining in [('UNKNOWN',1),('WAIT',1),('REJECT',0)]:
   with get_db() as c:
    # This test isolates joint-state routing for an enabled instrument. An
    # inactive fixture correctly becomes UNKNOWN before that routing runs.
    c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
    migrate(c);c.execute("INSERT OR REPLACE INTO scan_run_layers VALUES('run','daily','2026-03-09')")
    c.execute("INSERT OR REPLACE INTO scan_focus VALUES('s','prior','2026-03-09',?,?,?,'engineering fixture')",(start,end,start))
    result={'direction':'long','market':'us','last_data_time':'2026-03-09T15:30:00','grades':{},'score_card':{'joint_judgement':{'decision':state,'input_binding':{'task_id':'t','evaluation_stage':'daily_pool'},'notification_eligible':False}}}
    record(c,{'id':'t','stock_id':'s','scan_run_id':'run'},'result-'+state,result,'2026-03-09T18:00:00')
    self.assertEqual(c.execute('SELECT COUNT(*) FROM scan_focus').fetchone()[0],remaining)
    self.assertEqual(json.loads(c.execute('SELECT assessment_json FROM scan_condition_states WHERE task_id="t"').fetchone()[0])['state'],state)
