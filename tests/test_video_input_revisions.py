import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from web.services.video_research import VideoStore
class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.s=VideoStore(self.root/'jobs.db',self.root/'videos')
        source=self.root/'original.mov';source.write_bytes(b'fixture');self.sha=hashlib.sha256(source.read_bytes()).hexdigest()
        row=self.s.submit([str(source)],'course_video',True)[0];self.s.update(row['id'],stage='indexed',path=str(source),sha256=self.sha,duration=10.)
        run=self.s.queue_full(row['id'],10,0);self.chunk=run['chunks'][0]['id'];out=self.root/'old';out.mkdir();self.out=out
        (out/'pipeline.json').write_text(json.dumps({'status':'completed','video_sha256':self.sha,'requested_seconds':[0.,10.],'stages':[{'name':n,'exit_code':0} for n in ('transcribe','scene_frames','align','rule_cues','gt_candidates')]}))
        img=out/'old.png';Image.new('RGB',(4,4),'red').save(img)
        self.ev={'interval_seconds':[0.,10.],'video_provenance':{'video_sha256':self.sha},'video_binding_verified':True,'transcript_video_binding_verified':True,'frames':[{'path':str(img),'time_seconds':1.,'sha256':hashlib.sha256(img.read_bytes()).hexdigest()}],'transcript':{'segments':[{'source_line':1,'start':4.,'end':5.,'text':'example'}]},'review_required':['audio','semantic']}
        (out/'evidence.json').write_text(json.dumps(self.ev))
        with self.s.connect() as c:c.execute("UPDATE video_chunks SET stage='completed',analysis_dir=? WHERE id=?",(str(out),self.chunk))
        added=self.root/'extra.png';Image.new('RGB',(4,4),'blue').save(added);self.added=added
        self.manifest=self.root/'supplement.json';self.data={'video_sha256':self.sha,'frames':[{'actual_seconds':4.,'path':str(added),'sha256':hashlib.sha256(added.read_bytes()).hexdigest(),'status':'extracted'}]};self.save()
    def save(self):self.manifest.write_text(json.dumps(self.data))
    def test_revision_keeps_parent_recomputes_offsets_and_actual_frame_citations(self):
        old=(self.out/'evidence.json').read_bytes();result=self.s.supplement_frames(self.chunk,str(self.manifest));self.assertEqual((self.out/'evidence.json').read_bytes(),old)
        new=self.s.queue_chunk_model_review(self.chunk);self.assertEqual(result['revision']['parent_bundle_sha256'],hashlib.sha256(old).hexdigest());self.assertEqual(result['revision']['added_frames'][0]['frame_id'],1)
        dest=self.root/'preview';dest.mkdir()
        with patch('web.services.video_model.requests.Session') as transport:
            _,d=self.s.model_queue.payload(new,self.s.model_queue.settings(),dest);transport.assert_not_called()
        self.assertEqual(d['segment_frame_offsets'][0]['delta_from_segment_start_seconds'],0.);self.assertEqual(len(d['provided_frames']),2);self.assertFalse(d['audio_reviewed'])
        self.s.model_queue.configure({'max_frames':1});dest2=self.root/'limited';dest2.mkdir();_,limited=self.s.model_queue.payload(new,self.s.model_queue.settings(),dest2)
        proposal={'valuable_views':[{'claim':'visual','evidence_kind':'visual_observation','frame_ids':[1],'source_lines':[],'exact_source_quotes':[],'speaker_identity':'unknown','review_status':'pending','source_context':None,'condition_or_exception':None,'applicable_mode':None,'claim_kind':'observation','execution_action':None,'quote_bindings':[],'conditions':[],'review_questions':['无ASR语境，阶段待核'],'reasoning_context':None,'applicable_stage':'unknown','stage_quote_bindings':[],'unresolved_conditions':[],'context_review_status':'pending'}],'gt_candidates':[],'software_proposals':[],'unresolved_terms':[],'processing_errors':[]}
        self.assertFalse(self.s.model_queue.validate(new,proposal,limited)['citation_check_pass']);self.assertTrue(self.s.model_queue.validate(new,proposal,d)['citation_check_pass'])
    def test_invalid_source_image_and_times_no_partial_success(self):
        cases=[('video_sha256','different'),('time',10.),('time',-1.),('time',float('nan')),('image','corrupt')]
        for key,value in cases:
            with self.subTest(key=key,value=value):
                original=json.loads(json.dumps(self.data));image=self.added.read_bytes()
                if key=='video_sha256':self.data[key]=value
                elif key=='time':self.data['frames'][0]['actual_seconds']=value
                else:self.added.write_bytes(b'tampered')
                self.save()
                with self.assertRaises((ValueError,OSError)):self.s.supplement_frames(self.chunk,str(self.manifest))
                self.assertEqual(self.s.revisions(self.chunk),[]);self.assertEqual(list((self.root/'video-input-revisions').glob('*')) if (self.root/'video-input-revisions').exists() else [],[])
                self.data=original;self.added.write_bytes(image);self.save()
    def test_second_revision_retains_chain_and_duplicate_rejected(self):
        a=self.s.supplement_frames(self.chunk,str(self.manifest))
        with self.assertRaises(ValueError):self.s.supplement_frames(self.chunk,str(self.manifest))
        self.data['frames'][0]['actual_seconds']=6.;self.save();b=self.s.supplement_frames(self.chunk,str(self.manifest))
        self.assertEqual(b['revision']['parent_bundle_sha256'],a['revision']['bundle_sha256']);self.assertEqual(len(self.s.revisions(self.chunk)),2)
        latest=self.s.queue_chunk_model_review(self.chunk);self.assertEqual(latest['bundle_sha256'],b['revision']['bundle_sha256'])
    def test_failed_output_validation_cleans_revision_and_never_records_success(self):
        original=self.s.verify_output;calls=0
        def validate(*args):
            nonlocal calls
            calls+=1
            if calls==2:raise ValueError('simulated post-copy verification failure')
            return original(*args)
        with patch.object(self.s,'verify_output',side_effect=validate):
            with self.assertRaises(ValueError):self.s.supplement_frames(self.chunk,str(self.manifest))
        self.assertEqual(self.s.revisions(self.chunk),[]);self.assertEqual(list((self.root/'video-input-revisions').glob('*')),[])
    def test_frame_within_video_but_outside_chunk_rejected(self):
        run=self.s.full_run(self.s.chunk(self.chunk)['run_id']);self.s.update(run['video_id'],duration=20.)
        self.data['frames'][0]['actual_seconds']=15.;self.save()
        with self.assertRaises(ValueError):self.s.supplement_frames(self.chunk,str(self.manifest))
        self.assertEqual(self.s.revisions(self.chunk),[])
    def test_changed_revision_bundle_or_copied_image_cannot_be_queued(self):
        self.s.supplement_frames(self.chunk,str(self.manifest));record=self.s.revisions(self.chunk)[0];output=Path(record['analysis_dir']);image=output/'supplement-1.png';original=image.read_bytes();image.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.s.queue_chunk_model_review(self.chunk)
        image.write_bytes(original);bundle=output/'evidence.json';bundle.write_text(bundle.read_text()+' ')
        with self.assertRaises(ValueError):self.s.queue_chunk_model_review(self.chunk)
    def test_frame_refresh_preserves_reasons_and_deduplicates_exact_existing_frames(self):
        from types import SimpleNamespace
        def invoke(command,**kwargs):
            out=Path(command[command.index('--out')+1]);out.mkdir(parents=True)
            manifest={'video_sha256':self.sha,'frames':[{'actual_seconds':f['time_seconds']+.0001,'requested_seconds':f['time_seconds']+.0001,'path':f['path'],'sha256':f['sha256'],'status':'extracted','selection_reasons':['interval_start']} for f in self.ev['frames']]+self.data['frames']}
            (out/'manifest.json').write_text(json.dumps(manifest));(out/'scene_candidates.json').write_text(json.dumps({'strategy':'hybrid','selected_frames':2,'sampled_frames':4}))
            return SimpleNamespace(returncode=0,stdout='fake frame-only receipt',stderr='')
        with patch('web.services.video_research.subprocess.run',side_effect=invoke),patch.object(self.s,'invoke_pipeline',side_effect=AssertionError('ASR must not run')),patch('web.services.video_model.requests.Session') as network:
            result=self.s.refresh_chunk_frames(self.chunk);network.assert_not_called()
        self.assertEqual(result['selected_frames'],2);self.assertEqual(result['exact_existing_frame_duplicates'],1);self.assertEqual(result['added_frames'],1)
        self.assertEqual(result['selection_report']['strategy'],'hybrid');self.assertFalse(result['ASR_invoked']);self.assertEqual(len(self.s.revisions(self.chunk)),1)
    def test_invalid_refresh_settings_and_failed_command_do_not_create_revision(self):
        from types import SimpleNamespace
        with patch('web.services.video_research.subprocess.run') as process:
            with self.assertRaises(ValueError):self.s.refresh_chunk_frames(self.chunk,step=0)
            process.assert_not_called()
        with patch('web.services.video_research.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='fixture failure')):
            with self.assertRaises(ValueError):self.s.refresh_chunk_frames(self.chunk)
        self.assertEqual(self.s.revisions(self.chunk),[])
