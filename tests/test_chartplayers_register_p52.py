"""Real loopback companion HTTP + actual Web API. No capture/media/model calls."""
import importlib.util,json,os,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web.services.video_research import VideoStore
from web.services import chartplayers_bridge as bridge
from web.routes.video_research import router

class RegistrationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  spec=importlib.util.spec_from_file_location('p52_companion',bridge.COMPONENT);self.component=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.component)
  queue=self.root/'queue.json';queue.write_text('{"rows":[]}')
  self.remote=self.component.Store(queue,self.root/'companion')
  self.server=ThreadingHTTPServer(('127.0.0.1',0),self.component.make_handler(self.remote));self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
  self.addCleanup(self.close_server)
  self.web=VideoStore(self.root/'web.db',self.root/'managed')
  self.patches=[patch.dict(os.environ,{'ZQ_CHARTPLAYERS_PORT':str(self.server.server_port),'ZQ_CHARTPLAYERS_ROOT':str(self.remote.root),'ZQ_CHARTPLAYERS_LOCAL_KEY':self.remote.secret,'ZQ_VIDEO_MODEL_COMPARISON_FREEZE':'1'}),patch('web.routes.video_research.store',return_value=self.web)]
  for p in self.patches:p.start();self.addCleanup(p.stop)
  app=FastAPI();app.include_router(router);self.client=TestClient(app);self.addCleanup(self.client.close)
  self.url='https://www.chartplayers.com/detail?video_id=P52new'
 def close_server(self):
  self.server.shutdown();self.server.server_close();self.thread.join(timeout=2);self.remote.pool.shutdown(wait=True)
 def submit(self,**fields):
  response=self.client.post('/api/video-research/download',json={'sources':[self.url],'source_kind':'weekly_video',**fields});self.assertEqual(response.status_code,200,response.text);return response.json()['items'][0]
 def test_new_link_persists_in_real_companion_without_capture(self):
  r=self.submit(source_date='2026-10-03');reg=r['chartplayers']['registration'];self.assertTrue(reg['registered']);self.assertEqual(reg['registration_http_status'],201)
  self.assertEqual(reg['registration_version'],'sources-register-v1');self.assertEqual(reg['remote_source_id'],'weekly_video:P52new')
  saved=json.loads((self.remote.root/'download-state.json').read_text())['rows'];self.assertEqual(len(saved),1);self.assertEqual(saved[0]['date'],'2026-10-03');self.assertEqual(saved[0]['status'],'pending_capture');self.assertEqual(saved[0]['capture_count'],0)
  self.assertFalse(reg['automatic_download_started']);self.assertFalse(reg['automatic_capture_started']);self.assertFalse(self.remote.pool._threads)
  receipt=self.client.post(f"/api/video-research/{r['id']}/chartplayers/sync");self.assertEqual(receipt.status_code,200);self.assertEqual(receipt.json()['stage'],'awaiting_capture');self.assertTrue(receipt.json()['chartplayers']['registration']['registered'])
  self.assertFalse(self.web.tick());self.assertEqual(self.web.model_queue.list(),[])
  self.assertNotIn(self.remote.secret,self.client.get('/api/video-research').text)
 def test_repeat_source_reuses_task_remote_registration_and_unknown_date_fill(self):
  r=self.submit();self.assertEqual(self.submit()['id'],r['id']);self.assertEqual(len(self.remote.rows),1)
  response=self.client.post(f"/api/video-research/{r['id']}/chartplayers/register",json={'date':'2026-10-03'});self.assertEqual(response.status_code,200)
  reg=response.json()['chartplayers']['registration'];self.assertEqual(reg['registration_http_status'],200);self.assertFalse(reg['created']);self.assertTrue(reg['date_updated']);self.assertEqual(len(self.remote.rows),1)
 def test_remote_type_and_date_conflicts_do_not_lose_web_task(self):
  self.remote.register_source({'page_url':self.url,'source_kind':'daily_video'})
  r=self.submit();self.assertEqual(r['stage'],'registration_conflict');self.assertFalse(r['chartplayers']['registration']['registered']);self.assertEqual(len(self.web.list()),1);self.assertEqual(self.remote.rows['P52new']['source_kind'],'daily_video')
  other='https://www.chartplayers.com/detail?video_id=P52date';self.url=other;r=self.submit(source_date='2026-10-03')
  conflict=self.client.post(f"/api/video-research/{r['id']}/chartplayers/register",json={'date':'2026-10-04'}).json();self.assertEqual(conflict['stage'],'registration_conflict');self.assertEqual(self.remote.rows['P52date']['date'],'2026-10-03')
 def test_wrong_key_is_auth_unready_not_registered(self):
  with patch.dict(os.environ,{'ZQ_CHARTPLAYERS_LOCAL_KEY':'wrong-local-test-key'}):r=self.submit()
  self.assertEqual(r['stage'],'registration_auth_unready');self.assertEqual(r['chartplayers']['registration']['http_status'],403);self.assertEqual(self.remote.rows,{})
  retried=self.client.post(f"/api/video-research/{r['id']}/chartplayers/register",json={});self.assertEqual(retried.status_code,200);self.assertTrue(retried.json()['chartplayers']['registration']['registered'])
 def test_real_persistence_failure_rolls_remote_back_keeps_web_task_and_retries(self):
  state=self.remote.root/'download-state.json';backup=self.remote.root/'state-backup';state.rename(backup);state.mkdir()
  r=self.submit();self.assertEqual(r['stage'],'registration_failed');self.assertEqual(r['chartplayers']['registration']['http_status'],500);self.assertEqual(self.remote.rows,{})
  state.rmdir();backup.rename(state)
  response=self.client.post(f"/api/video-research/{r['id']}/chartplayers/register",json={});self.assertEqual(response.status_code,200);self.assertTrue(response.json()['chartplayers']['registration']['registered']);self.assertEqual(len(self.web.list()),1)
 def test_component_offline_task_persists(self):
  import socket
  with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  with patch.dict(os.environ,{'ZQ_CHARTPLAYERS_PORT':str(port)}):r=self.submit()
  self.assertEqual(r['stage'],'component_offline');self.assertEqual(len(self.web.list()),1);self.assertEqual(self.remote.rows,{})
 def test_old_queue_without_capability_does_not_post_registration(self):
  parent=self.component.make_handler(self.remote);calls=[]
  class Old(parent):
   def do_GET(self):self.send_json(200,{'rows':[]})
   def do_POST(self):calls.append(self.path);self.send_json(404,{'error':'not found'})
  old=ThreadingHTTPServer(('127.0.0.1',0),Old);thread=threading.Thread(target=old.serve_forever,daemon=True);thread.start()
  try:
   with patch.dict(os.environ,{'ZQ_CHARTPLAYERS_PORT':str(old.server_port)}):r=self.submit()
   self.assertEqual(r['stage'],'component_unsupported');self.assertFalse(r['chartplayers']['registration']['registered']);self.assertEqual(calls,[])
  finally:old.shutdown();old.server_close();thread.join(timeout=2)
 def test_register_404_after_capability_not_success(self):
  parent=self.component.make_handler(self.remote)
  class NoRegister(parent):
   def do_POST(self):self.send_json(404,{'error':'not found'})
  server=ThreadingHTTPServer(('127.0.0.1',0),NoRegister);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   with patch.dict(os.environ,{'ZQ_CHARTPLAYERS_PORT':str(server.server_port)}):r=self.submit()
   self.assertEqual(r['stage'],'component_unsupported');self.assertEqual(r['chartplayers']['registration']['http_status'],404);self.assertEqual(self.remote.rows,{})
  finally:server.shutdown();server.server_close();thread.join(timeout=2)
 def test_malformed_real_http_registration_response_keeps_task(self):
  parent=self.component.make_handler(self.remote);malformed=[{'source':['invalid']},{'created':True,'date_updated':False,'source':{}},{'created':'true','source_id':'weekly_video:P52new','source':{'video_id':'P52new'}}]
  class BadResponse(parent):
   def do_POST(self):self.send_json(201,malformed[0])
  server=ThreadingHTTPServer(('127.0.0.1',0),BadResponse);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   for index,bad in enumerate(list(malformed)):
    malformed[0]=bad;self.url='https://www.chartplayers.com/detail?video_id=P52bad'+str(index)
    with patch.dict(os.environ,{'ZQ_CHARTPLAYERS_PORT':str(server.server_port)}):r=self.submit()
    self.assertEqual(r['stage'],'registration_failed');self.assertFalse(r['chartplayers']['registration']['registered'])
   self.assertEqual(len(self.web.list()),3);self.assertEqual(self.remote.rows,{})
  finally:server.shutdown();server.server_close();thread.join(timeout=2)
 def test_unimplemented_course_and_signed_query_never_register(self):
  r=self.submit(source_kind='course_video');self.assertEqual(r['stage'],'component_unsupported');self.assertEqual(self.remote.rows,{})
  response=self.client.post('/api/video-research/download',json={'sources':[self.url+'&token=not-public'],'source_kind':'weekly_video'});self.assertEqual(response.status_code,400);self.assertEqual(len(self.web.list()),1)

if __name__=='__main__':unittest.main()
