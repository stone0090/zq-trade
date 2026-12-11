"""Real loopback HTTP only; synthetic model answers never certify quality."""
import copy,json,os,shutil,threading,time,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from tests.test_workflow_fixes import WorkflowFixture
from tests import test_scan_evidence_m30 as fixtures
from web.services.scan_evidence import BINDINGS
from web.services.scan_context import SUPPORT
from web.services.scan_joint_m29.contract import sha
from web.services.scan_model_transport import parameters
from web.services.vision_backend import analyze_two_layer

def answer(public):
 value={k:public[k] for k in BINDINGS}
 value.update(grades=dict(DL='S',PT='A-',LK='B',SF='1st',TY='A',DN='A'),
  evidence={k:dict(status='met',bar_ids=['b89'],reason='synthetic loopback evidence') for k in ('DL','PT','LK','SF','TY','DN')},
  segments=dict(structure=['b0','b89'],squeeze=['b86','b89'],momentum_observation=['b90','b93'],momentum_confirmation=['b91','b92','b93']))
 return value

def event(value):return ('data: '+json.dumps(value,ensure_ascii=False)+'\n\n').encode()

class ScanTransportTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp()
  self.gates=patch.dict(os.environ,{'ZQ_SCAN_MODEL_GATE_DIR':str(Path(self.tmp.name)/'gates')});self.gates.start();self.addCleanup(self.gates.stop)
  self.result=fixtures.EvidenceTests.result(self)
 def run_http(self,kind='stop',stage='daily_pool',protocol='json_v1',read=None,deadline=None):
  wire=[];calls=[]
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def do_GET(handler):
    telemetry={'summary':{'in_flight':1 if kind=='busy' else 0},'server':{'request_queue_depth':1 if kind=='queued' else 0}}
    if kind=='missing-metrics':telemetry['server']={}
    body=json.dumps(telemetry).encode();handler.send_response(200);handler.send_header('Content-Length',str(len(body)));handler.end_headers();handler.wfile.write(body)
   def do_POST(handler):
    payload=json.loads(handler.rfile.read(int(handler.headers['Content-Length'])));calls.append(payload)
    public=json.loads(payload['messages'][1]['content'][0]['text']);candidate=answer(public)
    if kind=='binding':candidate['task_id']='other-task'
    if kind=='schema':candidate.pop('grades')
    text=json.dumps(candidate,ensure_ascii=False)
    if kind=='fences':text='```json\n'+text+'\n```'
    if kind=='duplicate':text=text[:-1]+',"task_id":"other"}'
    if kind=='nonfinite':text=text[:-1]+',"extra":NaN}'
    finish='length' if kind=='length' else 'content_filter' if kind=='filter' else 'stop'
    if protocol=='sse_v1':
     body=event({'choices':[{'index':0,'delta':{'reasoning_content':'synthetic reasoning'},'finish_reason':None}]})
     body+=event({'choices':[{'index':0,'delta':{'content':text},'finish_reason':finish}]})
     body+=event({'choices':[],'usage':{'prompt_tokens':17,'completion_tokens':9}})
     if kind!='eof':body+=b'data: [DONE]\n\n'
    else:
     raw={'choices':[{'message':{'content':None if kind=='null' else text,'reasoning_content':'synthetic reasoning'},'finish_reason':finish}],'usage':{'prompt_tokens':17,'completion_tokens':9}}
     if kind=='multi':raw['choices']*=2
     body=json.dumps(raw,ensure_ascii=False).encode()
     if kind=='invalid':body=b'not JSON at all'
     if kind=='http':body=b'upstream failure'
    wire.append(body)
    handler.send_response(503 if kind=='http' else 302 if kind=='redirect' else 200)
    if kind=='redirect':handler.send_header('Location','http://127.0.0.1:18083/v1/chat/completions')
    handler.send_header('Content-Length',str(len(body)));handler.end_headers()
    try:
     if kind in ('timeout','deadline','zero'):
      if kind!='zero':handler.wfile.write(body[:10]);handler.wfile.flush()
      time.sleep(.6)
     handler.wfile.write(body if kind not in ('timeout','deadline') else body[10:]);handler.wfile.flush()
    except (BrokenPipeError,ConnectionResetError):pass
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  context={**SUPPORT,'task_id':'p55-task','scan_run_id':'p55-run','evaluation_stage':stage}
  context['context_sha256']=sha(context)
  result=copy.deepcopy(self.result);result['score_card']['scan_task_context']=context
  cfg={'scan_model_enabled':'1','scan_model_base_url':f'http://127.0.0.1:{server.server_port}/v1','scan_model_name':'synthetic-loopback-only','scan_model_transport_protocol':protocol}
  params=parameters(cfg)
  if read is not None:params['scan_model_read_timeout_seconds']=read
  if deadline is not None:params['scan_model_request_deadline_seconds']=deadline
  try:
   with patch('web.services.research_live.CompletedBarRuleBackend.analyze',return_value=result),patch('web.services.vision_backend.settings',return_value=cfg),patch('web.services.scan_model_transport.parameters',return_value=params):
    output=analyze_two_layer('TEST',None,self.tmp.name,task_id='p55-task',stage=stage,task_context=context)
  finally:server.shutdown();server.server_close();thread.join()
  self.assertEqual(len(calls),0 if kind in ('busy','queued','missing-metrics') else 1)
  joint=output['score_card']['joint_judgement'];folder=Path(joint['artifact_directory'])
  summary=json.loads((folder/'remote-completion.json').read_text())
  if kind in ('busy','queued','missing-metrics'):
   self.assertFalse(summary['model_called']);self.assertEqual(summary['remote_completion_state'],'not_submitted')
   return output,summary,folder,b''
  self.assertEqual(joint['input_binding']['task_id'],'p55-task');self.assertEqual(joint['input_binding']['evaluation_stage'],stage)
  self.assertEqual(joint['scan_task_context'],context)
  self.assertFalse(output['decision']['alert']['eligible'])
  self.assertEqual(output['grades'],result['grades'])
  self.assertTrue(all((folder/name).exists() for name in ('input.json','input.png','source_dataset.json','provenance.json','parameters.json','request.json','request_manifest.json','http.json')))
  saved=json.loads((folder/'request.json').read_text());self.assertEqual(saved,calls[0]);self.assertEqual(saved['max_tokens'],8192)
  self.assertNotIn('rule_grades',saved['messages'][1]['content'][0]['text'])
  capture=os.environ.get('P55_RECEIPTS_DIR')
  if capture:
   dest=Path(capture)/(self._testMethodName+'-'+stage+'-'+kind+'-'+protocol);shutil.copytree(folder,dest,dirs_exist_ok=True)
   (dest/'test-result.json').write_text(json.dumps({'output':output,'summary':summary,'HTTP_calls':len(calls)},ensure_ascii=False,indent=2))
  return output,summary,folder,wire[0]
 def test_stop_both_stages_retains_raw_usage_context_and_strict_answer(self):
  for stage in ('daily_pool','entry_review'):
   output,s,f,wire=self.run_http(stage=stage)
   self.assertEqual((f/'response.raw').read_bytes(),wire);self.assertEqual(s['finish_reason'],'stop')
   self.assertEqual(s['usage']['completion_tokens'],9);self.assertEqual(s['remote_completion_state'],'server_finished')
   self.assertTrue(s['output_schema_valid']);self.assertEqual(output['score_card']['joint_judgement']['original_grades']['PT'],'A-')
 def test_sse_stop_done_persists_exact_wire_and_reasoning(self):
  o,s,f,wire=self.run_http(protocol='sse_v1')
  self.assertEqual((f/'response-sse.raw').read_bytes(),wire);self.assertTrue((f/'stream-channel-reasoning_content.txt').exists());self.assertEqual(s['usage']['prompt_tokens'],17)
  self.assertTrue(s['output_schema_valid'])
 def test_length_and_filter_never_accept_even_valid_json(self):
  for kind in ('length','filter'):
   for protocol in ('json_v1','sse_v1'):
    o,s,f,wire=self.run_http(kind,protocol=protocol)
    self.assertEqual(s['remote_completion_state'],'server_finished');self.assertFalse(s['output_schema_valid']);self.assertEqual(o['score_card']['joint_judgement']['decision'],'UNKNOWN')
    self.assertTrue((f/'failure.json').exists())
 def test_strict_fences_duplicate_nonfinite_and_schema_rejected(self):
  for kind in ('fences','duplicate','nonfinite','schema','null','multi'):
   o,s,f,wire=self.run_http(kind);self.assertFalse(s['output_schema_valid']);self.assertEqual((f/'response.raw').read_bytes(),wire)
   self.assertEqual(o['score_card']['joint_judgement']['decision'],'UNKNOWN')
 def test_binding_mismatch_is_not_repaired(self):
  o,s,f,wire=self.run_http('binding');j=o['score_card']['joint_judgement']
  self.assertEqual(j['decision'],'UNKNOWN');self.assertTrue(j['issues']);self.assertIn('other-task',(f/'response-content.txt').read_text())
 def test_http_error_redirect_and_invalid_body_retained_without_retry(self):
  for kind in ('http','redirect','invalid'):
   o,s,f,wire=self.run_http(kind);self.assertFalse(s['output_schema_valid']);self.assertEqual((f/'response.raw').read_bytes(),wire)
   self.assertEqual(s['remote_completion_state'],'http_response_received' if kind=='invalid' else 'http_error_response')
 def test_timeout_and_deadline_keep_partial_remote_unknown(self):
  for kind,read,deadline in (('timeout',.1,2),('deadline',1,.2),('zero',.1,2)):
   o,s,f,wire=self.run_http(kind,read=read,deadline=deadline)
   self.assertEqual(s['remote_completion_state'],'unknown_remote_completion');self.assertFalse(s['output_schema_valid'])
   self.assertEqual((f/'response.raw').read_bytes(),b'' if kind=='zero' else wire[:10]);self.assertLess(s['elapsed_seconds'],.5)
 def test_sse_eof_is_unknown_without_done(self):
  o,s,f,wire=self.run_http('eof',protocol='sse_v1');self.assertEqual(s['remote_completion_state'],'unknown_remote_completion');self.assertFalse(s['output_schema_valid'])
  self.assertEqual((f/'response-sse.raw').read_bytes(),wire)
 def test_configuration_bounds_and_defaults(self):
  from web.services.runtime_settings import validate
  self.assertEqual(parameters({})['scan_model_max_tokens'],8192)
  for key,value in [('scan_model_max_tokens','255'),('scan_model_read_timeout_seconds','0'),('scan_model_request_deadline_seconds','7201'),('scan_model_transport_protocol','unknown')]:
   with self.assertRaises(ValueError):validate(key,value)

 def test_configuration_api_hot_save_and_invalid_batch_atomicity(self):
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  from web.routes.settings import router
  app=FastAPI();app.include_router(router)
  with TestClient(app) as client:
   values={r['key']:r['value'] for r in client.get('/api/settings').json()}
   self.assertEqual(values['scan_model_read_timeout_seconds'],'1200')
   self.assertEqual(values['scan_model_transport_protocol'],'json_v1')
   response=client.put('/api/settings',json={'items':[{'key':'scan_model_max_tokens','value':'4096'},{'key':'scan_model_transport_protocol','value':'sse_v1'}]})
   self.assertEqual(response.status_code,200)
   from web.services.vision_backend import settings
   self.assertEqual(parameters(settings())['scan_model_max_tokens'],4096)
   response=client.put('/api/settings',json={'items':[{'key':'scan_model_max_tokens','value':'2048'},{'key':'scan_model_read_timeout_seconds','value':'0'}]})
   self.assertEqual(response.status_code,400);self.assertEqual(parameters(settings())['scan_model_max_tokens'],4096)

 def test_unknown_remote_completion_blocks_later_scheduled_daily_and_focus(self):
  from web import config
  from web.database import get_db
  from web.services.analysis_tasks import AnalysisTaskManager
  from web.services.scanner import submit_scan
  from web.services.two_layer_scan import daily_start,daily_pending
  o,s,f,wire=self.run_http('timeout',read=.05,deadline=2)
  url=json.loads((f/'http.json').read_text())['url'].removesuffix('/chat/completions')
  cfg={'scan_model_enabled':'1','scan_model_base_url':url,'scan_model_name':'loopback-closed-now'}
  with get_db() as c:
   c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
   c.execute("INSERT INTO scan_focus VALUES('s','engineering-seed','2026-01-01','2000-01-01','2099-01-01','2000-01-01','seed')")
  manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
  def backend(*a,task_context=None,**kw):
   result=copy.deepcopy(self.result);result['score_card']['scan_task_context']=task_context;return result
  try:
   with patch('web.services.scanner.get_task_manager',return_value=manager),patch.object(manager,'start'),patch('web.services.scanner.market_open',return_value=True),patch('web.services.market_clock.validate_analysis_time',return_value='closed'),patch('web.services.research_live.CompletedBarRuleBackend.analyze',side_effect=backend),patch('web.services.vision_backend.settings',return_value=cfg),patch('requests.Session.request',side_effect=AssertionError('unresolved gate must prevent ALL later HTTP')):
    for layer in ('daily','focus'):
     day=daily_start() if layer=='daily' else None
     submit_scan(daily_pending(day) if layer=='daily' else None,automatic=layer=='focus',layer=layer,day=day,source='scheduled')
     with get_db() as c:task=dict(c.execute("SELECT * FROM analysis_tasks WHERE state='queued'").fetchone())
     manager.run_task(task['id'])
     with get_db() as c:
      row=c.execute('SELECT state,error_message FROM analysis_tasks WHERE id=?',(task['id'],)).fetchone()
      self.assertEqual(row[0],'completed',dict(row))
      result=json.loads(c.execute('SELECT result_json FROM scan_results WHERE task_id=?',(task['id'],)).fetchone()[0])
     joint=result['score_card']['joint_judgement'];folder=Path(joint['artifact_directory'])
     self.assertEqual(joint['decision'],'UNKNOWN');receipt=json.loads((folder/'remote-completion.json').read_text())
     self.assertFalse(receipt['model_called']);self.assertEqual(receipt['blocked_by'],'unresolved_remote_request')
   with get_db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)
  finally:manager.shutdown()

 def test_endpoint_lease_excludes_other_workers_and_aliases(self):
  from web.services.scan_model_gate import reserve,Blocked,path_for
  fixture=fixtures.EvidenceTests();fixture.tmp=self.tmp;r,p,a,f=fixture.bundle()
  payload={'messages':[{}, {'content':[{'text':json.dumps(p)}]}]}
  url='http://127.0.0.1:18888/v1/chat/completions';states=[]
  with reserve(url,payload,f):
   def other_worker():
    try:
     with reserve('http://localhost:18888/other',payload,f):states.append('incorrectly admitted')
    except Blocked as e:states.append(e.code)
   t=threading.Thread(target=other_worker);t.start();t.join()
  self.assertEqual(states,['endpoint_busy'])
  # Reopening from disk after the holder exits remains blocked: releasing the
  # OS lock never proves that a remote request ended.
  with self.assertRaises(Blocked):
   with reserve(url,payload,f):pass
  self.assertEqual(path_for(url),path_for('http://localhost:18888/other'))

 def test_completion_confirmation_requires_explicit_matching_receipt(self):
  from web.services.scan_model_gate import reserve,confirm_finished,path_for,Blocked
  fixture=fixtures.EvidenceTests();fixture.tmp=self.tmp;r,p,a,f=fixture.bundle();payload={'messages':[{}, {'content':[{'text':json.dumps(p)}]}]}
  url='http://localhost:18889/v1/chat/completions'
  with reserve(url,payload,f):pass
  evidence=Path(self.tmp.name)/'confirmation.json'
  value={'request_id':p['request_id'],'request_sha256':'wrong','remote_completion_state':'server_finished','confirmation_source':'explicit human reviewed receipt'}
  evidence.write_text(json.dumps(value))
  with self.assertRaises(ValueError):confirm_finished(url,p['request_id'],evidence)
  value['request_sha256']=sha(payload);evidence.write_text(json.dumps(value));confirm_finished(url,p['request_id'],evidence)
  record=json.loads(path_for(url).read_text());self.assertEqual(record['state'],'confirmed_server_finished')
  self.assertTrue(record['confirmation']['sha256'])

 def test_shared_service_busy_queue_or_unknown_metrics_never_submit(self):
  for kind in ('busy','queued','missing-metrics'):
   o,s,f,wire=self.run_http(kind);self.assertFalse(s['model_called']);self.assertFalse((f/'response.raw').exists())

 def test_real_saved_metrics_shape_offline(self):
  from web.services.scan_model_transport import admission_status
  # Shape from the saved M38 service-before receipt, not a live model query.
  sample={'summary':{'in_flight':0},'server':{'request_queue_depth':0}}
  self.assertEqual(admission_status(sample),(True,0,0))
  for queue in (None,False,'0',-1,1):
   sample['server']['request_queue_depth']=queue;self.assertFalse(admission_status(sample)[0])

if __name__=='__main__':unittest.main()
