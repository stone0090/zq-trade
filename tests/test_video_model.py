"""Engineering fake-response tests only. Never contacts a real model service."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from web.services.video_research import VideoStore

class VideoModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.s=VideoStore(self.root/'video.db',self.root/'videos');self.q=self.s.model_queue
        row=self.s.submit(['https://example.com/engineering.mov'],'course_video')[0];self.video=row['id']
        self.s.update(self.video,stage='analyzed',sha256='engineering-sha',path=str(self.root/'source.mov'),duration=10.,start=0.,end=10.)
        out=self.root/'evidence';out.mkdir();frames=[]
        for i in range(2):
            p=out/('frame'+str(i)+'.png');Image.new('RGB',(4,4),(i*20,0,0)).save(p)
            frames.append({'path':str(p),'time_seconds':i+1.,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
        self.bundle={'interval_seconds':[0.,10.],'video_provenance':{'video_sha256':'engineering-sha'},'video_binding_verified':True,'transcript_video_binding_verified':True,
            'asr_provenance':{'interval_text_complete':True},'frames':frames,'transcript':{'segments':[{'source_line':1,'start':1.,'end':2.,'text':'这是一个条件计划'}]},'review_required':['speaker','cutoff','audio']}
        self.path=out/'evidence.json';self.path.write_text(json.dumps(self.bundle,ensure_ascii=False))
        (out/'pipeline.json').write_text(json.dumps({'status':'completed','video_sha256':'engineering-sha','requested_seconds':[0.,10.],
            'stages':[{'name':s,'exit_code':0} for s in ('transcribe','scene_frames','align','rule_cues','gt_candidates')]}))
        self.s.update(self.video,analysis_dir=str(out));self.job=self.s.queue_model_review(self.video)
    def proposal(self):
        result={'valuable_views':[{'claim':'工程假响应：条件式表述','evidence_kind':'explicit_utterance','source_lines':[1],'frame_ids':[],'exact_source_quotes':['条件计划'],'speaker_identity':'unknown','review_status':'pending','source_context':'工程条件示例','condition_or_exception':None,'applicable_mode':None,'claim_kind':'rule','execution_action':None,'quote_bindings':[{'source_line':1,'quote':'条件计划'}],'conditions':[],'review_questions':[]}],
            'gt_candidates':[{'source_lines':[1],'frame_ids':[],'utterance_role':'conditional_plan','possible_verdict':'unknown','teacher_reason_candidate':'工程假响应，无模型质量证明',
                'qualified_gt':False,'answer_isolation_verified':False,'decision_cutoff':None,'market_alignment':None,'episode_group':None,'missing_evidence':['speaker','cutoff'],'source_context':'工程条件示例','condition_or_exception':None,'timeframe':None,'timeframe_evidence':None,'trigger_condition':'工程条件','preplanned_anchor':None,'decision_direction':None,'symbol':None,'verdict_status':'not_a_verdict','action_state':'wait','exact_source_quotes':['条件计划'],'quote_bindings':[{'source_line':1,'quote':'条件计划'}],'conditions':[],'review_questions':[]}],
            'software_proposals':[],'unresolved_terms':[],'processing_errors':[]}
        for group in ('valuable_views','gt_candidates'):
            for item in result[group]:
                item.update(reasoning_context={'start_line':1,'end_line':1,'example_background':'工程条件示例','background_quote_bindings':[{'source_line':1,'quote':'条件计划'}]},applicable_stage='watch',stage_quote_bindings=[{'source_line':1,'quote':'条件计划'}],unresolved_conditions=[],context_review_status='pending')
        return result
    def run_fake(self, proposal=None, content=None, finish='stop', http=200, frames=16, metrics=None):
        body={'choices':[{'message':{'content':content if content is not None else json.dumps(self.proposal() if proposal is None else proposal)},'finish_reason':finish}],'usage':{'test_only':True,'prompt_tokens':20,'completion_tokens':10}}
        raw=json.dumps(body).encode()
        with patch('web.services.video_model.frozen',return_value=False),patch('web.services.video_model.requests.Session') as session:
            self.q.configure({'execution_enabled':True,'base_url':'http://127.0.0.1:19999/v1','model_name':'engineering-fake-only','max_frames':frames})
            self.q.execute(self.job['id']);client=session.return_value.__enter__.return_value
            if metrics is not None:
                from unittest.mock import Mock
                receipts=[]
                for data in metrics:
                    receipt=Mock();receipt.status_code=200;receipt.json.return_value=data;receipts.append(receipt)
                client.get.side_effect=receipts
            response=client.post.return_value;response.status_code=http;response.content=raw;response.iter_content.return_value=[raw];response.json.return_value=body
            self.assertTrue(self.q.tick());client.post.assert_called_once()
        result=self.q.artifacts(self.job['id']);return result,raw,client.post.call_args.kwargs['json']
    def test_frozen_blocks_execute_worker_and_switch_without_network(self):
        with patch('web.services.video_model.frozen',return_value=True),patch('web.services.video_model.requests.Session') as transport:
            with self.assertRaises(ValueError):self.q.configure({'execution_enabled':True,'base_url':'http://127.0.0.1:19999/v1','model_name':'never-call'})
            with self.assertRaises(ValueError):self.q.execute(self.job['id'])
            self.assertFalse(self.q.tick());transport.assert_not_called()
        self.assertEqual(self.q.get(self.job['id'])['status'],'paused')
    def test_fake_pass_persists_inputs_raw_parameters_no_certification(self):
        result,raw,payload=self.run_fake();self.assertEqual(result['job']['status'],'completed_pending_review')
        self.assertFalse(result['semantic_reviewed']);self.assertEqual(result['qualified_GT_count'],0)
        out=Path(result['job']['artifact_dir']);self.assertEqual((out/'response.raw').read_bytes(),raw)
        self.assertEqual(hashlib.sha256((out/'input-bundle.json').read_bytes()).hexdigest(),self.job['bundle_sha256'])
        self.assertEqual(result['input-manifest']['provided_frames'][0]['frame_id'],0)
        self.assertEqual(len(payload['messages'][1]['content']),3)
        self.assertFalse(result['input-manifest']['teacher_identity_verified'])
        with patch('web.services.video_model.frozen',return_value=False):
            with self.assertRaises(ValueError):self.q.execute(self.job['id'])
    def test_missing_role_and_conditional_actual_verdict_rejected(self):
        for change in ('missing_role','allow'):
            with self.subTest(change=change):
                p=self.proposal()
                if change=='missing_role':del p['gt_candidates'][0]['utterance_role']
                else:p['gt_candidates'][0]['possible_verdict']='allow'
                result,_,_=self.run_fake(p);self.assertEqual(result['job']['status'],'rejected')
                self.assertTrue(result['validation']['errors'])
    def test_unsupplied_frame_quote_and_self_certification_rejected(self):
        for change in ('omitted_frame','bad_quote','certified'):
            p=self.proposal()
            if change=='omitted_frame':p['valuable_views'][0].update(frame_ids=[1],evidence_kind='visual_observation')
            if change=='bad_quote':p['valuable_views'][0]['exact_source_quotes']=['不存在的原文']
            if change=='certified':p['gt_candidates'][0]['qualified_gt']=True
            result,_,_=self.run_fake(p,frames=1);self.assertEqual(result['job']['status'],'rejected')
    def test_invalid_json_nonobject_truncated_and_http_fail_preserved(self):
        for content,finish,http in (('not json','stop',200),('null','stop',200),('[]','stop',200),('{}','length',200),('{}','stop',503)):
            result,raw,_=self.run_fake(content=content,finish=finish,http=http)
            self.assertIn(result['job']['status'],('failed','rejected'))
            self.assertEqual((Path(result['job']['artifact_dir'])/'response.raw').read_bytes(),raw)
        self.assertEqual(len(self.q.get(self.job['id'])['attempt_history']),5)
        self.assertEqual(len({a['artifact_dir'] for a in self.q.get(self.job['id'])['attempt_history']}),5)
    def test_changed_input_fails_before_transport(self):
        self.path.write_text(self.path.read_text()+' ')
        with patch('web.services.video_model.frozen',return_value=False),patch('web.services.video_model.requests.Session') as transport:
            self.q.configure({'execution_enabled':True,'base_url':'http://127.0.0.1:19999/v1','model_name':'engineering-fake-only'});self.q.execute(self.job['id']);self.q.tick();transport.assert_not_called()
        self.assertEqual(self.q.get(self.job['id'])['status'],'failed')
    def test_credentials_external_url_and_redirect_rejected(self):
        for url in ('https://remote.example/v1','http://name:secret@localhost:18083/v1','http://localhost:18083/v1?key=x'):
            with self.assertRaises(ValueError):self.q.configure({'base_url':url})
        result,_,_=self.run_fake(http=302);self.assertEqual(result['job']['status'],'failed')
    def test_running_serial_guard_no_second_request(self):
        with self.s.connect() as c:c.execute("UPDATE model_jobs SET status='running' WHERE id=?",(self.job['id'],))
        with patch('web.services.video_model.frozen',return_value=False),patch('web.services.video_model.requests.Session') as transport:
            self.q.configure({'execution_enabled':True,'base_url':'http://127.0.0.1:19999/v1','model_name':'engineering-fake-only'});self.assertFalse(self.q.tick());transport.assert_not_called()
    def test_real_frame_time_difference_is_explicit_not_exact_alignment(self):
        self.bundle['transcript']['segments'][0].update(start=9.,end=9.5)
        self.path.write_text(json.dumps(self.bundle,ensure_ascii=False));self.job=self.s.queue_model_review(self.video)
        result,_,_=self.run_fake(frames=1)
        self.assertEqual(result['input-manifest']['segment_frame_offsets'],[{'source_line':1,'nearest_provided_frame_id':0,'delta_from_segment_start_seconds':-8.}])
        self.assertIn('not_verified_contemporaneous',result['input-manifest']['frame_association_kind'])
    def test_port_lock_prevents_other_worker_request(self):
        import fcntl
        with patch('web.services.video_model.frozen',return_value=False),patch('web.services.video_model.requests.Session') as transport:
            self.q.configure({'execution_enabled':True,'base_url':'http://127.0.0.1:19999/v1','model_name':'engineering-fake-only'});self.q.execute(self.job['id'])
            with (Path(tempfile.gettempdir())/'zq-video-model-port-19999.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                self.assertFalse(self.q.tick());transport.assert_not_called()
                fcntl.flock(lock,fcntl.LOCK_UN)
            self.assertEqual(self.q.get(self.job['id'])['status'],'queued')
    def test_interrupted_attempt_retained_and_not_automatically_replayed(self):
        with self.s.connect() as c:
            c.execute("UPDATE model_jobs SET status='running',artifact_dir='/old-attempt' WHERE id=?",(self.job['id'],))
            c.execute("INSERT INTO model_attempts(id,job_id,artifact_dir,status) VALUES('old',?,'/old-attempt','running')",(self.job['id'],))
        with patch('web.services.video_model.frozen',return_value=True),patch('web.services.video_model.requests.Session') as transport:
            self.q.start();self.s.stop();transport.assert_not_called()
        r=self.q.get(self.job['id']);self.assertEqual(r['status'],'interrupted')
        self.assertEqual(r['attempt_history'][0]['artifact_dir'],'/old-attempt')
    def test_timeout_unknown_blocks_replay_and_other_jobs_until_idle_confirmation(self):
        import requests
        with patch('web.services.video_model.frozen',return_value=False),patch('web.services.video_model.requests.Session') as transport:
            self.q.configure({'execution_enabled':True,'base_url':'http://127.0.0.1:19999/v1','model_name':'engineering-fake-only','read_timeout_seconds':900,'thinking_budget':1024,'max_tokens':8192})
            self.q.execute(self.job['id']);client=transport.return_value.__enter__.return_value
            client.post.side_effect=requests.exceptions.ReadTimeout('engineering simulated timeout, no real HTTP')
            self.assertTrue(self.q.tick());self.assertEqual(client.post.call_args.kwargs['timeout'],(10,900))
            r=self.q.get(self.job['id']);self.assertEqual(r['remote_completion_state'],'unknown_remote_completion')
            out=Path(r['artifact_dir']);self.assertEqual(json.loads((out/'parameters.json').read_text())['read_timeout_seconds'],900)
            receipt=json.loads((out/'runtime-observation.json').read_text())
            self.assertEqual(receipt['requested_thinking_budget'],1024);self.assertEqual(receipt['requested_max_tokens'],8192)
            self.assertIsNone(receipt['effective_thinking_budget']);self.assertEqual(receipt['thinking_budget_verification'],'unverified')
            self.assertFalse(json.loads((out/'remote-completion.json').read_text())['server_finished'])
            with self.assertRaises(ValueError):self.q.execute(self.job['id'])
            self.assertFalse(self.q.tick());self.assertEqual(client.post.call_count,1)
            self.q.execute(self.job['id'],True)
            self.assertTrue((out/'operator-idle-confirmation.json').is_file())
            self.assertEqual(self.q.get(self.job['id'])['status'],'queued')
    def test_timeout_bounds_and_server_finish_are_distinct(self):
        for value in (0,59,1801,float('inf')):
            with self.assertRaises(ValueError):self.q.configure({'read_timeout_seconds':value})
        result,_,_=self.run_fake(content='{}',finish='length')
        self.assertEqual(result['job']['remote_completion_state'],'server_finished')
        self.assertEqual(result['job']['status'],'failed')
    def test_full_input_preparation_scopes_frames_and_does_not_call_model(self):
        run=self.s.queue_full(self.video,10,0)
        with self.s.connect() as c:c.execute("UPDATE video_chunks SET stage='completed',analysis_dir=? WHERE run_id=?",(str(self.path.parent),run['id']))
        self.q.configure({'max_frames':1})
        with patch('web.services.video_model.requests.Session') as transport:
            prepared=self.s.prepare_full_model_inputs(run['id']);transport.assert_not_called()
        self.assertEqual(len(prepared['blocks']),1);self.assertEqual(len(prepared['segments']),1)
        self.assertEqual(len(prepared['provided_frames']),1);self.assertEqual(prepared['omitted_frames'][0]['frame_id'],1)
        self.assertEqual(prepared['provided_frames'][0]['chunk_id'],run['chunks'][0]['id'])
        self.assertEqual(prepared['model_requests_sent'],0);self.assertEqual(self.q.get(self.job['id'])['attempts'],0)
        self.assertEqual(self.q.get(self.job['id'])['status'],'paused')
    def test_frozen_preview_sends_schema_and_supported_thinking_protocol_without_network(self):
        with patch('web.services.video_model.frozen',return_value=True),patch('web.services.video_model.requests.Session') as transport:
            for thinking in (True,False):
                self.q.configure({'enable_thinking':thinking})
                preview=self.q.prepare(self.job['id']);out=Path(preview['preview_dir']);payload=json.loads((out/'request.json').read_text())
                self.assertIs(payload['enable_thinking'],thinking);self.assertNotIn('chat_template_kwargs',payload)
                self.assertEqual(preview['runtime-observation']['consistency'],'not_sent')
                self.assertIsNone(preview['runtime-observation']['effective_thinking'])
                schema=json.loads((out/'output-schema.json').read_text())
                transmitted=json.loads(payload['messages'][0]['content'].split('严格遵循以下输出JSON Schema（合法枚举不得改名）：\n')[1])
                self.assertEqual(schema,transmitted);self.assertEqual(schema['$id'],'local-video-extraction-v4')
                self.assertIn('hypothetical_example',payload['messages'][0]['content']);self.assertIn('成交量',payload['messages'][0]['content'])
                self.assertEqual(preview['parameters']['request_sha256'],hashlib.sha256((out/'request.json').read_bytes()).hexdigest())
            transport.assert_not_called()
        self.assertEqual(self.q.get(self.job['id'])['attempts'],0);self.assertEqual(self.q.get(self.job['id'])['status'],'paused')
    def test_missing_and_invalid_evidence_kind_have_distinct_errors(self):
        for value,expected in ((None,'evidence_kind missing'),('asr','evidence_kind invalid')):
            p=self.proposal()
            if value is None:del p['valuable_views'][0]['evidence_kind']
            else:p['valuable_views'][0]['evidence_kind']=value
            result,_,_=self.run_fake(p);self.assertEqual(result['job']['status'],'rejected')
            self.assertTrue(any(expected in e for e in result['validation']['errors']))
    def test_review_context_and_timeframe_need_evidence(self):
        for change in ('context_missing','timeframe_without_evidence','bad_reference','bad_quote'):
            p=self.proposal();g=p['gt_candidates'][0]
            if change=='context_missing':del g['source_context']
            else:
                g['timeframe']='engineered-hourly'
                if change!='timeframe_without_evidence':g['timeframe_evidence']={'quote':'未提供的周期标签','source_lines':[99 if change=='bad_reference' else 1],'frame_ids':[]}
            result,_,_=self.run_fake(p);self.assertEqual(result['job']['status'],'rejected')
        p=self.proposal();p['gt_candidates'][0]['utterance_role']='hypothetical_example'
        result,_,_=self.run_fake(p);self.assertEqual(result['job']['status'],'completed_pending_review')
        self.assertEqual(result['qualified_GT_count'],0)
    def test_runtime_thinking_needs_attributable_server_receipt(self):
        from web.services.video_model import runtime_observation
        before={'summary':{'in_flight':0,'requests_started':4,'requests_completed':4}}
        after={'summary':{'in_flight':0,'requests_started':5,'requests_completed':5},'latest':{'timestamp_unix':15.,'model':'fake','endpoint':'/chat/completions','prompt_tokens':20,'completion_tokens':10,'thinking_enabled':True}}
        usage={'prompt_tokens':20,'completion_tokens':10}
        self.assertEqual(runtime_observation(True,before,after,10,20,'fake',usage)['consistency'],'matched')
        self.assertEqual(runtime_observation(False,before,after,10,20,'fake',usage)['consistency'],'mismatch')
        for change in ('extra_request','stale','wrong_model','usage_mismatch','missing_boolean'):
            altered=copy.deepcopy(after)
            if change=='extra_request':altered['summary']['requests_started']=6
            if change=='stale':altered['latest']['timestamp_unix']=5
            if change=='wrong_model':altered['latest']['model']='other'
            if change=='usage_mismatch':altered['latest']['completion_tokens']=11
            if change=='missing_boolean':del altered['latest']['thinking_enabled']
            r=runtime_observation(True,before,altered,10,20,'fake',usage)
            self.assertEqual(r['consistency'],'unverified');self.assertIsNone(r['effective_thinking'])
    def test_previous_artifact_remains_unknown_without_receipt(self):
        result,_,_=self.run_fake();out=Path(result['job']['artifact_dir']);(out/'runtime-observation.json').unlink()
        before=hashlib.sha256((out/'response.raw').read_bytes()).hexdigest();r=self.q.artifacts(self.job['id'])
        self.assertEqual(r['runtime-observation']['consistency'],'unverified');self.assertIsNone(r['runtime-observation']['effective_thinking'])
        self.assertEqual(before,hashlib.sha256((out/'response.raw').read_bytes()).hexdigest())
    def test_worker_saves_effective_mode_receipt_without_changing_quality_flags(self):
        before={'summary':{'in_flight':0,'requests_started':4,'requests_completed':4}}
        for effective in (True,False):
            after={'summary':{'in_flight':0,'requests_started':5,'requests_completed':5},'latest':{'timestamp_unix':15.,'model':'engineering-fake-only','endpoint':'/chat/completions','prompt_tokens':20,'completion_tokens':10,'thinking_enabled':effective}}
            with patch('web.services.video_model.time.time',side_effect=[10.,20.]):
                result,_,_=self.run_fake(metrics=[before,after])
            receipt=result['runtime-observation'];self.assertIs(receipt['effective_thinking'],effective)
            self.assertEqual(receipt['consistency'],'matched' if effective else 'mismatch')
            self.assertEqual(result['qualified_GT_count'],0);self.assertFalse(result['semantic_reviewed'])
            with self.s.connect() as c:c.execute("UPDATE model_jobs SET status='paused' WHERE id=?",(self.job['id'],))
    def test_thinking_budget_bounds_are_atomic_and_total_budget_independent(self):
        for budget in (0,-1,True,False,1.5,'1024',4096,8192):
            before=self.q.settings()
            with self.assertRaises(ValueError):self.q.configure({'thinking_budget':budget})
            self.assertEqual(self.q.settings(),before)
        self.q.configure({'thinking_budget':1024,'max_tokens':8192})
        self.assertEqual(self.q.settings()['thinking_budget'],1024)
        with self.assertRaises(ValueError):self.q.configure({'max_tokens':1024})
        self.assertEqual(self.q.settings()['max_tokens'],8192)
        self.q.configure({'thinking_budget':None,'max_tokens':256});self.assertIsNone(self.q.settings()['thinking_budget'])
    def test_budget_preview_preserves_full_input_schema_and_old_configuration(self):
        with self.s.connect() as c:
            cfg=json.loads(c.execute("SELECT value FROM settings WHERE key='model_config'").fetchone()[0]);cfg.pop('thinking_budget',None)
            c.execute("UPDATE settings SET value=? WHERE key='model_config'",(json.dumps(cfg),))
        self.assertIsNone(self.q.settings()['thinking_budget'])
        with patch('web.services.video_model.requests.Session') as transport:
            first=self.q.prepare(self.job['id']);payload1=json.loads((Path(first['preview_dir'])/'request.json').read_text())
            self.q.configure({'max_tokens':8192,'thinking_budget':1024})
            second=self.q.prepare(self.job['id']);payload2=json.loads((Path(second['preview_dir'])/'request.json').read_text())
            transport.assert_not_called()
        self.assertEqual(payload1['messages'],payload2['messages']);self.assertEqual(payload2['thinking_budget'],1024)
        self.assertEqual(payload2['max_tokens'],8192);self.assertEqual(second['parameters']['thinking_budget'],1024)
        self.assertEqual(second['runtime-observation']['requested_thinking_budget'],1024)
        self.assertEqual(second['runtime-observation']['requested_max_tokens'],8192)
        self.assertEqual(self.q.get(self.job['id'])['attempts'],0)
    def test_fake_worker_records_budget_without_claiming_actual_enforcement(self):
        self.q.configure({'max_tokens':8192,'thinking_budget':1024})
        result,_,payload=self.run_fake()
        self.assertEqual(payload['thinking_budget'],1024);self.assertEqual(payload['max_tokens'],8192)
        receipt=result['runtime-observation'];self.assertEqual(receipt['requested_thinking_budget'],1024)
        self.assertEqual(receipt['requested_max_tokens'],8192);self.assertIsNone(receipt['effective_thinking_budget'])
        self.assertEqual(receipt['thinking_budget_verification'],'not_reported_by_metrics')
    def test_api_budget_types_and_cross_total_rejection(self):
        from web.routes.video_research import ModelSettings,model_settings
        from fastapi import HTTPException
        from pydantic import ValidationError
        base={'base_url':'http://127.0.0.1:19999/v1','model_name':'engineering-fake-only'}
        for value in (True,False,1.5,'1024',0,-1,8192):
            with self.assertRaises(ValidationError):ModelSettings(**base,thinking_budget=value)
        valid=ModelSettings(**base,max_tokens=8192,thinking_budget=1024)
        with patch('web.routes.video_research.store',return_value=self.s),patch('web.services.video_model.requests.Session') as transport:
            self.assertEqual(model_settings(valid)['thinking_budget'],1024)
            with self.assertRaises(HTTPException) as raised:model_settings(ModelSettings(**base,max_tokens=1024,thinking_budget=1024))
            self.assertEqual(raised.exception.status_code,400);transport.assert_not_called()
