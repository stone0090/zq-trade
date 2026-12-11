"""Offline API regression, synthetic engineering fixtures; no teacher/model credit."""
import base64,copy,json,tempfile,unittest,hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web.routes import video_research as routes
from web.services.video_support_review import digest,SupportReview,cited_frames,review_frames

class VideoSupportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.out=self.root/'video-model-artifacts'/'job'/'attempt';self.out.mkdir(parents=True)
        def save(n,d):(self.out/n).write_text(json.dumps(d))
        frame=self.root/'source.png';frame.write_bytes(b'engineering test pixels')
        seg=[{'source_line':1,'start':0,'end':1,'text':'original source'}];self.frames=[{'frame_id':0,'actual_seconds':0.5,'sha256':digest(frame),'path':str(frame)}]
        self.bundle=self.root/'evidence.json';self.bundle.write_text(json.dumps({'transcript':{'segments':seg},'frames':[{'time_seconds':0.5,'path':str(frame),'sha256':digest(frame)}]}))
        self.manifest={'bundle_sha256':digest(self.bundle),'segments':seg,'provided_frames':self.frames};save('input-manifest.json',self.manifest);(self.out/'input-bundle.json').write_bytes(self.bundle.read_bytes())
        self.proposal={'valuable_views':[{'id':'v','claim':'original claim','frame_ids':[0],'conditions':[]}],'cross_partition_dependencies':[{'original':'keep'}]};save('response-content.txt',self.proposal)
        save('response-assembled.json',{'choices':[{'message':{'content':(self.out/'response-content.txt').read_text()}}]})
        request={'messages':[{}, {'content':[{'type':'text','text':json.dumps(self.manifest)},{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(frame.read_bytes()).decode()}}]}]};save('request.json',request);save('parameters.json',{'request_sha256':digest(self.out/'request.json')});save('validation.json',{'citation_check_pass':False})
        self.job={'id':'job','status':'rejected','bundle_path':str(self.bundle),'bundle_sha256':digest(self.bundle),'artifact_dir':str(self.out)}
        self.store=SimpleNamespace(db=self.root/'video_research.db',model_queue=SimpleNamespace(get=lambda ident:self.job if ident=='job' else self.missing()))
        self.service=SupportReview(self.store);app=FastAPI();app.include_router(routes.router);self.patch=patch.object(routes,'store',return_value=self.store);self.patch.start();self.client=TestClient(app);self.url='/api/video-research/model/jobs/job/support-review'
        state=self.service.detail('job');self.body={'source_fingerprint':state['source_fingerprint'],'view_id':'v','reviewer':'synthetic reviewer','semantic_status':'needs_correction','semantic_notes':'known engineering failure','unresolved_issues':['causal/required error'],'actual_dependencies_status':'needs_correction','actual_dependencies_notes':'actual dependency mismatch','topic_followups':['later topic, no evidence credit'],'frame_reviews':[{'frame_id':0,'actual_seconds':0.5,'frame_sha256':self.frames[0]['sha256'],'summary':'test pixels','support':'unknown','method':'actual_pixels_viewed','rationale':'not verified support'}]}
    def missing(self):raise KeyError('job')
    def tearDown(self):self.client.close();self.patch.stop();self.temp.cleanup()
    def test_normal_api_appends_and_rejection_survives(self):
        with patch('requests.Session',side_effect=AssertionError('no remote HTTP')):
            raw=(self.out/'response-content.txt').read_bytes();r=self.client.post(self.url,json=self.body);self.assertEqual(r.status_code,200,r.text);state=self.client.get(self.url).json();self.assertEqual(len(state['history']),1);self.assertFalse(state['knowledge_admission']['allowed']);self.assertFalse(state['reviewer_identity_authenticated']);self.assertEqual(self.job['status'],'rejected');self.assertEqual((self.out/'response-content.txt').read_bytes(),raw)
    def test_nearest_and_self_cert_rejected(self):
        b=copy.deepcopy(self.body);b['frame_reviews'][0].update(method='nearest_time_mapping',support='supports');self.assertEqual(self.client.post(self.url,json=b).status_code,400);b=copy.deepcopy(self.body);b['qualified_GT']=1;self.assertEqual(self.client.post(self.url,json=b).status_code,400)
    def test_source_manifest_change_rejected(self):
        m=copy.deepcopy(self.manifest);m['segments'][0]['text']='changed';(self.out/'input-manifest.json').write_text(json.dumps(m));self.assertEqual(self.client.get(self.url).status_code,400)
    def test_real_frame_change_rejected(self):
        Path(self.frames[0]['path']).write_bytes(b'changed actual');self.assertEqual(self.client.get(self.url).status_code,400)
    def test_nested_distinct_reference_requires_review(self):
        self.assertEqual(cited_frames({'frame_ids':[0],'conditions':[{'frame_ids':[1]}],'relations':[{'frame_ids':[2]}]}),{0,1,2})
    def test_review_chain_tamper_detected(self):
        self.client.post(self.url,json=self.body);p=self.root/'video-support-reviews/job/reviews.jsonl';row=json.loads(p.read_text());row['review']['semantic_notes']='tampered';p.write_text(json.dumps(row)+'\n');self.assertEqual(self.client.get(self.url).status_code,400)
    def test_malformed_frame_and_old_fingerprint(self):
        b=copy.deepcopy(self.body);b['frame_reviews'][0]['frame_id']=[];self.assertEqual(self.client.post(self.url,json=b).status_code,400);b=copy.deepcopy(self.body);b['source_fingerprint']['answer_sha256']='wrong';self.assertEqual(self.client.post(self.url,json=b).status_code,400)
    def test_format_or_reviewed_fields_never_repair_rejected_job(self):
        b=copy.deepcopy(self.body);b.update(semantic_status='reviewed',unresolved_issues=[],actual_dependencies_status='reviewed');b['frame_reviews'][0]['support']='supports';r=self.client.post(self.url,json=b);self.assertEqual(r.status_code,200);self.assertFalse(r.json()['state']['knowledge_admission']['eligible_for_separate_review']);self.assertEqual(self.job['status'],'rejected')
    def test_nested_second_frame_API_missing_then_complete_review(self):
        # A legitimate two-frame engineering fixture: all source attachments agree.
        frame=self.root/'second.png';frame.write_bytes(b'second engineering frame')
        second={'frame_id':1,'actual_seconds':0.75,'sha256':digest(frame),'path':str(frame)}
        bundle=json.loads(self.bundle.read_text());bundle['frames'].append({'time_seconds':0.75,'path':str(frame),'sha256':digest(frame)});self.bundle.write_text(json.dumps(bundle));self.job['bundle_sha256']=digest(self.bundle)
        self.manifest['bundle_sha256']=digest(self.bundle);self.manifest['provided_frames'].append(second);(self.out/'input-manifest.json').write_text(json.dumps(self.manifest));(self.out/'input-bundle.json').write_bytes(self.bundle.read_bytes())
        self.proposal['valuable_views'][0]['conditions']=[{'frame_ids':[1]}];(self.out/'response-content.txt').write_text(json.dumps(self.proposal));(self.out/'response-assembled.json').write_text(json.dumps({'choices':[{'message':{'content':(self.out/'response-content.txt').read_text()}}]}))
        request=json.loads((self.out/'request.json').read_text());request['messages'][1]['content'][0]['text']=json.dumps(self.manifest);request['messages'][1]['content'].append({'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(frame.read_bytes()).decode()}});(self.out/'request.json').write_text(json.dumps(request));(self.out/'parameters.json').write_text(json.dumps({'request_sha256':digest(self.out/'request.json')}))
        state=self.client.get(self.url);self.assertEqual(state.status_code,200);self.assertEqual([x['frame_id'] for x in state.json()['items'][0]['frames']],[0,1])
        b=copy.deepcopy(self.body);b['source_fingerprint']=state.json()['source_fingerprint'];self.assertEqual(self.client.post(self.url,json=b).status_code,400)
        extra=copy.deepcopy(b['frame_reviews'][0]);extra.update(frame_id=1,actual_seconds=0.75,frame_sha256=second['sha256']);b['frame_reviews'].append(extra);r=self.client.post(self.url,json=b);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['state']['original_job_status'],'rejected');self.assertFalse(r.json()['state']['knowledge_admission']['allowed'])
    def test_manifest_time_and_mapping_API_rejected(self):
        original=(self.out/'input-manifest.json').read_bytes()
        for key,value in [('actual_seconds',0.6),('frame_id',1)]:
            changed=copy.deepcopy(self.manifest);changed['provided_frames'][0][key]=value;(self.out/'input-manifest.json').write_text(json.dumps(changed));self.assertEqual(self.client.get(self.url).status_code,400);(self.out/'input-manifest.json').write_bytes(original)
    def test_request_image_tamper_even_updated_claimed_hash_rejected(self):
        request=json.loads((self.out/'request.json').read_text());request['messages'][1]['content'][1]['image_url']['url']='data:image/png;base64,'+base64.b64encode(b'changed embedded pixels').decode();(self.out/'request.json').write_text(json.dumps(request));(self.out/'parameters.json').write_text(json.dumps({'request_sha256':digest(self.out/'request.json')}));self.assertEqual(self.client.get(self.url).status_code,400)
    def test_associated_action_and_predecessor_frames_included(self):
        view={'frame_ids':[0],'action_refs':['a']};p={'actions':[{'id':'a','conditions':[{'frame_ids':[1]}],'after':['b']},{'id':'b','frame_ids':[2],'after':['a']}]};self.assertEqual(review_frames(view,p),{0,1,2})
