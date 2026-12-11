"""Real API/bytes/full decode engineering tests. Synthetic media, no capture/model."""
import hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web.services.video_research import VideoStore,media_python
from web.services import chartplayers_bridge as bridge
from web.routes.video_research import router

class BridgeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.component_root=self.root/'component';self.component_root.mkdir()
  self.store=VideoStore(self.root/'video.db',self.root/'managed')
  self.patches=[patch.dict(os.environ,{'ZQ_CHARTPLAYERS_ROOT':str(self.component_root),'ZQ_VIDEO_MODEL_COMPARISON_FREEZE':'1'}),patch.object(bridge,'online',return_value=True),patch.object(bridge,'register_source',return_value={'state':'awaiting_capture','registered':False,'reason':'P51 legacy capture fixture; registration covered by P52'}),patch('web.routes.video_research.store',return_value=self.store)]
  for p in self.patches:p.start();self.addCleanup(p.stop)
  app=FastAPI();app.include_router(router);self.client=TestClient(app);self.addCleanup(self.client.close)
  self.url='https://www.chartplayers.com/detail?video_id=P51test'
  self.row={'video_id':'P51test','page_url':self.url,'source_kind':'weekly_video','date':'2026-10-03','queue_order':0,'status':'pending_capture','capture_count':0,'path':None}
  self.write_state()
 def write_state(self):
  (self.component_root/'download-state.json').write_text(json.dumps({'rows':[self.row]}))
 def submit(self):
  r=self.client.post('/api/video-research/download',json={'sources':[self.url],'source_kind':'weekly_video'});self.assertEqual(r.status_code,200,r.text);return r.json()['items'][0]['id']
 def sync(self,ident):
  r=self.client.post(f'/api/video-research/{ident}/chartplayers/sync');self.assertEqual(r.status_code,200,r.text);return r.json()
 def media(self):
  p=self.component_root/'weekly_video/P51test/video.mp4';p.parent.mkdir(parents=True,exist_ok=True)
  script='''import av,numpy as np,sys
c=av.open(sys.argv[1],'w');v=c.add_stream('mpeg4',rate=25);v.width=64;v.height=64;v.pix_fmt='yuv420p';a=c.add_stream('aac',rate=48000);a.layout='mono'
for i in range(50):
 f=av.VideoFrame.from_ndarray(np.zeros((64,64,3),dtype=np.uint8),format='rgb24')
 for pkt in v.encode(f):c.mux(pkt)
for pkt in v.encode():c.mux(pkt)
for i in range(94):
 f=av.AudioFrame.from_ndarray(np.zeros((1,1024),dtype=np.float32),format='fltp',layout='mono');f.sample_rate=48000;f.pts=i*1024
 for pkt in a.encode(f):c.mux(pkt)
for pkt in a.encode():c.mux(pkt)
c.close()
'''
  r=subprocess.run([media_python(),'-c',script,str(p)],capture_output=True,text=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr)
  info=bridge.full_probe(p,2)
  self.row.update(status='downloaded',capture_count=1,path=str(p),file_bytes=p.stat().st_size,sha256=bridge.sha_file(p),expected_player_duration_seconds=2,**info);self.write_state();return p
 def verify(self,ident):
  r=self.client.post(f'/api/video-research/{ident}/chartplayers/verify');self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['stage'],'queued_validation');self.store.tick();return self.store.get(ident)
 def test_pending_metadata_dedup_no_capture_no_model(self):
  ident=self.submit();self.assertEqual(self.submit(),ident)
  row=self.sync(ident);self.assertEqual(row['stage'],'awaiting_capture');self.assertFalse(row['chartplayers']['capture_observed']);self.assertIsNone(row['path'])
  self.assertFalse(self.store.tick());self.assertEqual(self.store.model_queue.list(),[])
  for tail,body in [('analyze',{'start':0,'end':1}),('full-analysis',{}),('chartplayers/verify',{})]:self.assertEqual(self.client.post(f'/api/video-research/{ident}/{tail}',json=body).status_code,400)
  bad=self.client.post('/api/video-research/download',json={'sources':[self.url],'source_kind':'daily_video'});self.assertEqual(bad.status_code,400)
 def test_component_offline_and_auth_blocked_remain_distinct(self):
  ident=self.submit()
  with patch.object(bridge,'online',return_value=False):self.assertEqual(self.sync(ident)['stage'],'component_offline')
  self.row.update(status='blocked',capture_count=1,last_response_diagnostics={'http_status':200,'response_bytes':913});self.write_state()
  row=self.sync(ident);self.assertEqual(row['stage'],'capture_blocked');self.assertTrue(row['chartplayers']['capture_observed']);self.assertFalse(row['chartplayers']['file_saved'])
  self.row['last_response_diagnostics']['http_status']=403;self.write_state();self.assertEqual(self.sync(ident)['stage'],'auth_required')
 def test_missing_registration_and_receipt_conflict(self):
  ident=self.submit();self.row['video_id']='other';self.write_state();self.assertEqual(self.sync(ident)['stage'],'source_not_registered')
  self.row['video_id']='P51test';self.row['source_kind']='daily_video';self.write_state();self.assertEqual(self.sync(ident)['stage'],'invalid_receipt')
 def test_legacy_first_frame_is_not_silently_upgraded(self):
  self.media();self.row.pop('media_validation_version');self.row['status']='downloaded_unverified';self.write_state();ident=self.submit();r=self.sync(ident)
  self.assertEqual(r['stage'],'file_saved');self.assertFalse(r['chartplayers']['full_decode']);self.assertIsNone(r['path'])
  self.assertEqual(self.client.post(f'/api/video-research/{ident}/chartplayers/verify').status_code,400)
 def test_actual_decode_import_mapping_then_only_manual_offline_queue(self):
  source=self.media();ident=self.submit();r=self.verify(ident);self.assertEqual(r['stage'],'indexed',r)
  self.assertTrue(r['chartplayers']['full_decode']);self.assertFalse(r['chartplayers']['semantic_review']);self.assertEqual(r['qualified_gt'],0)
  self.assertNotEqual(source,Path(r['path']));self.assertEqual(bridge.sha_file(source),r['sha256']);self.assertEqual(r['sha256'],r['chartplayers']['validation']['managed_file_sha256'])
  self.assertEqual(r['chartplayers']['date'],'2026-10-03');self.assertEqual(r['chartplayers']['queue_order'],0)
  response=self.client.post(f'/api/video-research/{ident}/analyze',json={'start':0,'end':1});self.assertEqual(response.status_code,200);self.assertEqual(response.json()['stage'],'queued_analysis')
  self.assertIsNone(response.json()['analysis_dir']);self.assertEqual(self.store.model_queue.list(),[])
 def test_sha_failure_and_file_changed_after_validation_block_analysis(self):
  source=self.media();ident=self.submit();self.row['sha256']='0'*64;self.write_state();r=self.verify(ident);self.assertEqual(r['stage'],'validation_failed');self.assertFalse(r['chartplayers']['full_decode'])
  self.row['sha256']=bridge.sha_file(source);self.write_state();r=self.verify(ident);self.assertEqual(r['stage'],'indexed')
  Path(r['path']).write_bytes(b'changed');self.assertEqual(self.client.post(f'/api/video-research/{ident}/analyze',json={'start':0,'end':1}).status_code,400)
  self.assertEqual(self.client.post(f'/api/video-research/{ident}/full-analysis',json={}).status_code,400)
 def test_invalid_media_actual_full_decode_not_indexed(self):
  self.media();p=Path(self.row['path']);p.write_bytes(b'not-media');self.row.update(sha256=bridge.sha_file(p),file_bytes=p.stat().st_size);self.write_state();r=self.verify(self.submit());self.assertEqual(r['stage'],'validation_failed');self.assertIsNone(r['sha256'])
 def test_signed_parameters_rejected_and_observations_not_exposed(self):
  self.assertEqual(self.client.post('/api/video-research/download',json={'sources':[self.url+'&token=DO_NOT_SAVE'],'source_kind':'weekly_video'}).status_code,400)
  self.row['observations']=[{'url':'https://polyv.net/media?token=DO_NOT_SAVE'}];self.row['error']='signed url DO_NOT_SAVE';self.row['attempt_history']=[{'status':'blocked','url':'DO_NOT_SAVE'}];self.write_state();ident=self.submit();self.sync(ident)
  self.assertNotIn('DO_NOT_SAVE',self.client.get('/api/video-research').text)
 def test_claimed_duration_coverage_independently_rejected(self):
  self.media();self.row['expected_player_duration_seconds']=20;self.write_state();r=self.verify(self.submit());self.assertEqual(r['stage'],'validation_failed');self.assertFalse(r['chartplayers']['full_decode'])
 def test_source_path_escape_not_accepted(self):
  self.media();p=self.root/'outside.mp4';p.write_bytes(Path(self.row['path']).read_bytes());self.row['path']=str(p);self.write_state();r=self.verify(self.submit());self.assertEqual(r['stage'],'validation_failed')

if __name__=='__main__':unittest.main()
