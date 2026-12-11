import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from web.services.video_research import VideoStore

class CompletedImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.s=VideoStore(self.root/'jobs.db',self.root/'video');self.source=self.root/'original.mov';self.source.write_bytes(b'engineering fixture')
        self.sha=hashlib.sha256(self.source.read_bytes()).hexdigest();self.out=self.root/'completed';self.out.mkdir()
        stages=[{'name':n,'exit_code':0} for n in ('transcribe','scene_frames','align','rule_cues','gt_candidates')]
        (self.out/'pipeline.json').write_text(json.dumps({'status':'completed','video_sha256':self.sha,'requested_seconds':[0.,30.],'stages':stages,'native_sample_time_gaps':[[1,2]]}))
        (self.out/'evidence.json').write_text(json.dumps({'interval_seconds':[0.,30.],'video_binding_verified':True,'transcript_video_binding_verified':True,'video_provenance':{'video_sha256':self.sha}}))
        self.failed=self.root/'failed';self.failed.mkdir();(self.failed/'pipeline.json').write_text(json.dumps({'status':'failed','video':str(self.source),'requested_seconds':[0.,30.],'stages':[{'name':'transcribe','exit_code':1}]}))
        self.plan=self.root/'plan.json';self.data={'video_path':str(self.source),'video_sha256':self.sha,'source_kind':'course_video','duration_seconds':30.,'chunk_seconds':30.,'overlap_seconds':0.,'full_video_analysis_completed':False,'chunks':[{'chunk_id':0,'start':0.,'end':30.,'pipeline_path':str(self.out/'pipeline.json'),'evidence_path':str(self.out/'evidence.json')}]};self.plan.write_text(json.dumps(self.data))
    def test_import_verified_outputs_history_idempotency_no_pipeline(self):
        with patch.object(self.s,'probe',return_value={'duration':30.}),patch.object(self.s,'invoke_pipeline',side_effect=AssertionError('must not rerun')):
            run=self.s.import_completed_plan(str(self.plan),{'0':[str(self.failed)]})
            self.assertEqual(run['actual_processed_seconds'],30.);self.assertTrue(run['full_video_analysis_completed']);self.assertFalse(run['native_audio_sample_coverage_verified']);self.assertFalse(run['semantic_reviewed']);self.assertEqual(run['qualified_GT_count'],0)
            self.assertEqual([a['stage'] for a in run['attempts']],['failed','completed']);self.assertEqual(run['chunks'][0]['attempts'],2)
            other=self.s.import_completed_plan(str(self.plan),{'0':[str(self.failed)]});self.assertEqual(other['id'],run['id']);self.assertEqual(len(other['attempts']),2);self.assertFalse(self.s.tick_full())
    def test_bad_source_or_output_rejected_without_partial_db(self):
        with patch.object(self.s,'probe',return_value={'duration':30.}):
            self.source.write_bytes(b'changed')
            with self.assertRaises(ValueError):self.s.import_completed_plan(str(self.plan))
            self.source.write_bytes(b'engineering fixture');(self.out/'pipeline.json').write_text('{}')
            with self.assertRaises(ValueError):self.s.import_completed_plan(str(self.plan))
            self.assertEqual(self.s.list(),[]);self.assertEqual(self.s.full_runs(),[])
    def test_failed_attempt_wrong_interval_rejected(self):
        f=json.loads((self.failed/'pipeline.json').read_text());f['requested_seconds']=[0,20];(self.failed/'pipeline.json').write_text(json.dumps(f))
        with patch.object(self.s,'probe',return_value={'duration':30.}):
            with self.assertRaises(ValueError):self.s.import_completed_plan(str(self.plan),{'0':[str(self.failed)]})
        self.assertEqual(self.s.list(),[])
    def test_partial_attempt_keeps_requested_and_executed_ranges_and_gap(self):
        pipeline=json.loads((self.out/'pipeline.json').read_text());pipeline['requested_seconds']=[0.,29.];(self.out/'pipeline.json').write_text(json.dumps(pipeline))
        self.data['chunks'][0]['end']=29.;self.plan.write_text(json.dumps(self.data))
        track={'requested_video_seconds':[0.,30.],'native_audio_seconds':[0.,29.],'actual_audio_intersection_seconds':[0.,29.],'no_audio_track_video_intervals':[[29.,30.]]}
        with patch.object(self.s,'probe',return_value={'duration':30.}),patch.object(self.s,'track_plan',return_value=track):
            with self.assertRaises(ValueError):self.s.import_completed_plan(str(self.plan))
            run=self.s.import_completed_plan(str(self.plan),{'0':[str(self.failed)]},True)
        self.assertEqual(run['actual_processed_seconds'],29.);self.assertFalse(run['full_video_analysis_completed']);self.assertEqual(run['chunks'][0]['requested_video_seconds'],[0.,30.]);self.assertEqual(run['chunks'][0]['executed_seconds'],[0.,29.]);self.assertEqual(run['missing_video_intervals'],[[29.,30.]])
        self.assertEqual(run['no_audio_track_video_intervals'],[[29.,30.]]);self.assertFalse(run['native_audio_sample_coverage_verified']);self.assertEqual(len(run['attempts']),2)
