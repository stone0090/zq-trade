"""M66/M67 bridge acceptance, engineering fixtures only, isolated from normal DB."""
import os,sys,json,tempfile,unittest,copy,zipfile,io
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,'/Users/stone/Code/local-llm-benchmark/scripts/video_evidence')
from test_qualification_m66 import Qualification
from rules_fixture_m67 import create
from web.services.video_gt_workflow import Store,FIELDS
from web.app import app
from fastapi.testclient import TestClient
class Workflow(unittest.TestCase):
 def setUp(self):
  self.fixture=Qualification();self.fixture.setUp();self.root=self.fixture.root;self.store=Store(self.root/'web')
  self.env=patch.dict(os.environ,{'ZQ_VIDEO_CASE_REVIEW_ENABLED':'1','ZQ_VIDEO_CASE_REVIEW_DIR':str(self.store.root),'ZQ_VIDEO_CASE_REVIEW_SAVED_SOURCES':'[]'});self.env.start();self.client=TestClient(app)
  self.net=patch('requests.sessions.Session.request',side_effect=AssertionError('network forbidden'));self.net.start()
  from audit_cases import fingerprint
  self.packet=self.client.post('/api/video-case-review/source',json={'candidate_source':{'path':str(self.fixture.source),'sha256':fingerprint(self.fixture.source)},'label':'ENGINEERING FIXTURE NOT TEACHER GT'}).json();self.rules=create(self.root/'rules')
 def tearDown(self):
  self.net.stop();self.client.close();self.env.stop();self.fixture.tearDown()
 def post(self,suffix,body):return self.client.post('/api/video-case-review'+suffix,json=body)
 def evidence(self,fields=None):
  c=self.fixture.packet['cases'][0];data={'case_id':c['case_id'],'revision_id':self.packet['revision_id'],'reviewer':'ENGINEERING-FAKE-REVIEWER','note':'engineering fixture, no real listening','fields':fields if fields is not None else {k:copy.deepcopy(v) for k,v in c.items() if k in FIELDS},'explicit_external_review':True}
  r=self.post('/packets/'+self.packet['id']+'/evidence',data);self.assertEqual(r.status_code,200,r.text);self.packet=r.json();return data
 def admit(self,check=False):
  return self.post('/packets/'+self.packet['id']+('/independent-check' if check else '/admit'),{'case_ids':[self.fixture.packet['cases'][0]['case_id']],'revision_id':self.packet['revision_id'],'reviewer':'ENGINEERING-INDEPENDENT-FAKE','note':'isolated structural qualification only','explicit_independent_review':True})
 def publish(self):
  self.evidence();r=self.admit();self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['admission_allowed']);r=self.post('/export',{'rules_ref':self.rules});self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_legacy_verified_text_and_model_candidate_never_becomes_GT(self):
  self.evidence({'reviews':{k:{'status':'verified','reviewer':'old','reviewed_at':'2026-10-07T01:00:00+08:00','evidence':'old text only'} for k in self.fixture.packet['cases'][0]['reviews']}})
  r=self.admit();self.assertTrue(r.status_code==422 or not r.json()['admission_allowed']);self.assertIsNone(self.store.ledger());self.assertEqual(self.packet['qualified_GT_count'],0)
 def test_complete_actual_API_chain_fixture_excluded_and_public_private_isolated(self):
  out=self.publish();status=self.client.get('/api/video-case-review').json();self.assertEqual(status['qualification']['engineering_fixture_rows'],1);self.assertEqual(status['qualification']['actual_teacher_GT'],0);self.assertEqual(status['qualified_GT_count'],0)
  r=self.client.get('/api/video-case-review/exports/'+out['id']+'/public.zip');self.assertEqual(r.status_code,200);z=zipfile.ZipFile(io.BytesIO(r.content));self.assertNotIn('answers.json',z.namelist())
  for n in z.namelist():self.assertNotIn(b'PRIVATE_ANSWER',z.read(n));self.assertNotIn(str(self.root).encode(),z.read(n))
  m=json.loads(z.read('inputs.json'));self.assertEqual(m['schema'],'public-video-blind-input-v3');self.assertTrue(m['cases'][0]['engineering_fixture']);self.assertEqual(m['frozen_rules']['binding']['origin'],'engineering_fixture')
  private=self.client.get('/api/video-case-review/exports/'+out['id']+'/private-answers');self.assertIn('PRIVATE_ANSWER',private.text);self.assertEqual(private.json()['public_manifest_sha256'],out['public_manifest']['sha256']);self.assertEqual(Path(out['private_answers']['path']).stat().st_mode&0o777,0o600)
  rounds=self.post('/exports/'+out['id']+'/rounds',{});self.assertEqual(rounds.status_code,200,rounds.text);self.assertEqual(len(rounds.json()['inputs']),3);self.assertEqual(len({r['input_sha256'] for r in rounds.json()['inputs']}),1);self.assertEqual(rounds.json()['model_requests'],0)
 def test_missing_rules_old_M66_export_rejected(self):
  self.evidence();self.assertTrue(self.admit().json()['admission_allowed']);r=self.post('/export',{});self.assertEqual(r.status_code,422,r.text);self.assertFalse(self.store.exports())
 def test_source_or_qualification_ref_tamper_refused(self):
  self.evidence();self.fixture.cert_path.write_text('changed');r=self.admit();self.assertTrue(r.status_code==422 or not r.json()['admission_allowed']);self.assertIsNone(self.store.ledger())
 def test_bad_teacher_audio_and_wrong_certificate_refused(self):
  for key,value in [('audio_listened',False),('speaker_role','learner'),('image_is_decision_only',False)]:
   old=self.fixture.cert[key];self.fixture.cert[key]=value;self.fixture.freeze();self.evidence();r=self.admit();self.assertTrue(r.status_code==422 or not r.json()['admission_allowed']);self.fixture.cert[key]=old
 def test_stale_revision_and_original_model_mutation_refused(self):
  old=self.packet['revision_id'];data=self.evidence();data['revision_id']=old;self.assertEqual(self.post('/packets/'+self.packet['id']+'/evidence',data).status_code,422)
  data['revision_id']=self.packet['revision_id'];data['fields']={'model_candidate_original':{'spoof':True}};self.assertEqual(self.post('/packets/'+self.packet['id']+'/evidence',data).status_code,422)
 def test_global_ledger_audit_prevents_duplicate_or_split_leakage(self):
  self.evidence();self.assertTrue(self.admit().json()['admission_allowed']);r=self.admit();self.assertTrue(r.status_code==422 or not r.json()['admission_allowed']);self.assertEqual(len(json.loads(Path(self.store.ledger()['ledger']['path']).read_text())),1)
 def test_same_rule_version_changed_bytes_and_old_sources_refused(self):
  out=self.publish();changed=create(self.root/'same-version',text='工程不同规则版本内容，仍是工程夹具。');r=self.post('/export',{'rules_ref':changed});self.assertEqual(r.status_code,422,r.text)
  package=json.loads(Path(self.rules['path']).read_text());Path(package['sources'][0]['path']).write_text('tampered');self.assertEqual(self.post('/exports/'+out['id']+'/rounds',{}).status_code,422)
 def test_page_pending_and_decision_frame_context(self):
  self.assertEqual(self.client.get('/video-case-review').status_code,200);c=self.packet['candidates'][0]['case'];frame=self.client.get(f'/api/video-case-review/packets/{self.packet["id"]}/cases/{c["case_id"]}/frames/0');self.assertEqual(frame.status_code,200);self.assertTrue(frame.content.startswith(b'\x89PNG'))
  context=self.client.get(f'/api/video-case-review/packets/{self.packet["id"]}/cases/{c["case_id"]}/context');self.assertEqual(context.status_code,200,context.text);self.assertFalse(context.json()['audio_or_semantics_verified'])

 def test_future_complete_bar_refused_by_actual_API(self):
  from test_qualification_m66 import write
  c=self.fixture.packet['cases'][0];bars=[{'timestamp':'2026-10-01T11:00:00+08:00','open':1,'high':2,'low':0,'close':1,'volume':5}];c['market_data']=write(Path(c['market_data']['path']),bars)
  timing=json.loads(Path(c['bar_time_contract']['path']).read_text());timing['canonical_data']=c['market_data'];timing['original_data']=write(Path(timing['original_data']['path']),bars);c['bar_time_contract']=write(Path(c['bar_time_contract']['path']),timing);self.fixture.freeze();self.evidence();r=self.admit();self.assertTrue(r.status_code==422 or not r.json()['admission_allowed']);self.assertIsNone(self.store.ledger())
 def test_cross_split_overlapping_structure_global_ledger_refused(self):
  from test_qualification_m66 import write
  self.evidence();self.assertTrue(self.admit().json()['admission_allowed']);source=json.loads(self.fixture.source.read_text());source['candidates'][0]['candidate_id']='engineering-new-cross-split';other=self.root/'second-source.json';ref=write(other,source)
  r=self.post('/source',{'candidate_source':ref,'label':'ENGINEERING CROSS SPLIT'});self.assertEqual(r.status_code,200,r.text);self.packet=r.json();c=self.fixture.packet['cases'][0];c.update(case_id='engineering-new-cross-split',candidate_id='engineering-new-cross-split',structure_group='other-name-same-interval',episode_group='other-name-same-interval',structure_representative_case_id='engineering-new-cross-split',split='calibration');self.fixture.freeze();self.evidence();r=self.admit();self.assertTrue(r.status_code==422 or not r.json()['admission_allowed']);self.assertEqual(len(json.loads(Path(self.store.ledger()['ledger']['path']).read_text())),1)

 def test_existing_Web_artifacts_pending_frames_then_explicit_receipt_admission(self):
  from test_qualification_m66 import write
  from audit_cases import fingerprint
  from qualification import binding
  artifacts=self.root/'web-artifacts';artifacts.mkdir();bundle=json.loads(self.fixture.bundle_path.read_text());segments=[{'source_line':1,**bundle['transcript']['segments'][0]}];bundle['transcript']['segments']=segments
  write(artifacts/'input-bundle.json',bundle);write(artifacts/'input-manifest.json',{'source_kind':'weekly_video','segments':segments,'provided_frames':[{'frame_id':0,'actual_seconds':2,**self.fixture.image}]})
  model={'source_lines':[1],'frame_ids':[0],'symbol':'ENGINEERING','possible_verdict':'allow','utterance_role':'teacher_verdict'}
  for name in ['proposal.json','proposal-expanded.json']:write(artifacts/name,{'gt_candidates':[model]})
  (artifacts/'response-content.txt').write_text('ENGINEERING model candidate not teacher evidence');write(artifacts/'response-assembled.json',{'engineering_fixture':True})
  self.packet=self.store.register(artifacts,'ENGINEERING EXISTING WEB');item=self.packet['candidates'][0];self.assertEqual(len(item['frames']),1);self.assertEqual(item['source_status'],'pending');self.assertEqual(self.packet['qualified_GT_count'],0)
  case=item['case'];receipt=json.loads(Path(case['source_receipt']['path']).read_text());receipt.update(video_binding_verified=True,transcript_video_binding_verified=True);receipt['review']={'status':'verified','reviewer':'ENGINEERING-FAKE','reviewed_at':'2026-10-07T01:00:00+08:00','review_scope':'engineering source binding only','evidence':self.fixture.packet['cases'][0]['reviews']['teacher_identity']['evidence_ref']};receipt_ref=write(self.root/'external-reviewed-receipt.json',receipt)
  original=self.fixture.packet['cases'][0];original.update(case_id=case['case_id'],candidate_id=case['candidate_id'],source_receipt=receipt_ref,structure_representative_case_id=case['case_id'],video_interval_seconds=receipt['derived_video_interval_seconds'],raw_utterance=receipt['derived_selected_asr_text']);self.fixture.freeze();self.evidence();r=self.admit();self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['admission_allowed']);self.assertEqual(self.store.audit_ledger()['actual_teacher_GT'],0)
  self.assertEqual(self.store.snapshot(self.packet['id'])[1]['cases'][0]['model_candidate_original'],model)

 def test_explicit_disabled_entry_is_respected(self):
  with patch.dict(os.environ,{'ZQ_VIDEO_CASE_REVIEW_ENABLED':'0'}):
   self.assertFalse(self.client.get('/api/video-case-review/status').json()['enabled']);self.assertEqual(self.client.get('/video-case-review').status_code,404)
