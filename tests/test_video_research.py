import tempfile
import unittest
from pathlib import Path
from web.services.video_research import VideoStore
class VideoResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.s=VideoStore(self.root/'jobs.db',self.root/'videos')
    def test_url_dedup_type_conflict_and_persistence(self):
        url='https://example.com/course.mp4'
        a=self.s.submit([url], 'course_video')[0]
        self.assertEqual(a['id'],self.s.submit([url], 'course_video')[0]['id'])
        with self.assertRaises(ValueError):self.s.submit([url], 'weekly_video')
        self.assertEqual(VideoStore(self.s.db).get(a['id'])['stage'],'queued_download')
        self.assertFalse(self.s.settings()['model_enabled'])
    def test_html_page_unsupported_and_bad_sources(self):
        r=self.s.submit(['https://example.com/watch?id=1'],'course_video')[0]
        self.assertEqual(r['stage'],'unsupported')
        for u in ('file:///tmp/a.mp4','https://name:password@example.com/a.mp4'):
            with self.assertRaises(ValueError):self.s.submit([u],'course_video')
    def test_real_bytes_invalid_media_not_indexed(self):
        p=self.root/'invalid.mov';p.write_text('<html>not video</html>')
        r=self.s.submit([str(p)],'weekly_video',True)[0]
        self.s.tick();r=self.s.get(r['id'])
        self.assertEqual(r['stage'],'failed');self.assertIsNone(r['sha256'])
        self.assertFalse(list((self.root/'videos').rglob('*.partial')))
    def test_transaction_does_not_leave_partial_submission(self):
        with self.assertRaises(ValueError):self.s.submit(['https://example.com/a.mp4','bad'],'course_video')
        self.assertEqual(self.s.list(),[])
    def test_recovery_and_interval_guard(self):
        r=self.s.submit(['https://example.com/a.mov'],'daily_video')[0]
        with self.assertRaises(ValueError):self.s.queue_analysis(r['id'],0,30)
        self.s.update(r['id'],stage='analyzing')
        self.s.start();self.s.stop()
        self.assertEqual(self.s.get(r['id'])['stage'],'failed')
    def test_root_change_only_new_jobs(self):
        a=self.s.submit(['https://example.com/a.mp4'],'course_video')[0]
        self.s.set_root(str(self.root/'other'))
        b=self.s.submit(['https://example.com/b.mp4'],'course_video')[0]
        self.assertNotEqual(a['root'],b['root'])

class FullVideoTests(unittest.TestCase):
    setUp = VideoResearchTests.setUp
    def source(self):
        r=self.s.submit(['https://example.com/full.mov'],'course_video')[0]
        self.s.update(r['id'],stage='indexed',path=str(self.root/'source.mov'),sha256='test-sha',duration=30.)
        return r['id']
    def mark_completed(self, run, ordinals):
        import json
        for chunk in run['chunks']:
            if chunk['ordinal'] not in ordinals:continue
            out=self.root/chunk['id'];out.mkdir(exist_ok=True)
            (out/'pipeline.json').write_text(json.dumps({'status':'completed','video_sha256':'test-sha','requested_seconds':[chunk['start'],chunk['end']],
                'stages':[{'name':s,'exit_code':0} for s in ('transcribe','scene_frames','align','rule_cues','gt_candidates')]}))
            (out/'evidence.json').write_text(json.dumps({'video_binding_verified':True,'transcript_video_binding_verified':True,'video_provenance':{'video_sha256':'test-sha'}}))
            with self.s.connect() as c:c.execute("UPDATE video_chunks SET stage='completed',analysis_dir=? WHERE id=?",(str(out),chunk['id']))
    def test_full_intervals_and_plan_is_not_actual_coverage(self):
        ident=self.source();r=self.s.queue_full(ident,12,3)
        self.assertEqual([(c['start'],c['end']) for c in r['chunks']],[(0.,12.),(9.,21.),(18.,30.)])
        self.assertEqual(r['actual_processed_seconds'],0)
        self.assertFalse(r['full_video_analysis_completed'])
        self.assertEqual(self.s.queue_full(ident,12,3)['id'],r['id'])
        for chunk,overlap in [(0,0),(10,10),(float('inf'),0),(10,-1)]:
            with self.assertRaises(ValueError):self.s.queue_full(ident,chunk,overlap)
    def test_partial_union_no_overlap_double_count_and_failure_preserves(self):
        r=self.s.queue_full(self.source(),12,3)
        self.mark_completed(r,[0,1])
        with self.s.connect() as c:
            c.execute("UPDATE video_chunks SET stage='failed' WHERE run_id=? AND ordinal=2",(r['id'],))
        check=self.s.full_run(r['id']);self.assertEqual(check['actual_processed_seconds'],21.)
        self.assertEqual(check['transcribed_processed_intervals'],[[0.,12.],[9.,21.]])
        self.assertEqual(check['status'],'partial');self.assertFalse(check['full_video_analysis_completed'])
        self.s.resume_full(r['id']);check=self.s.full_run(r['id'])
        self.assertEqual([c['stage'] for c in check['chunks']],['completed','completed','pending'])
        self.mark_completed(r,[2])
        check=self.s.full_run(r['id']);self.assertEqual(check['actual_processed_seconds'],30.)
        self.assertTrue(check['full_video_analysis_completed']);self.assertFalse(check['audio_reviewed'])
        self.assertEqual(check['qualified_GT_count'],0)
    def test_recovery_only_pending_work_and_keep_attempt_history(self):
        r=self.s.queue_full(self.source(),20,5);first=r['chunks'][0];last=r['chunks'][1]
        self.mark_completed(r,[0])
        with self.s.connect() as c:
            c.execute("UPDATE video_chunks SET stage='running' WHERE id=?",(last['id'],))
            c.execute("INSERT INTO chunk_attempts(id,chunk_id,analysis_dir,stage) VALUES('attempt',?,'/old-evidence','running')",(last['id'],))
        self.s.recover();fresh=VideoStore(self.s.db).full_run(r['id'])
        self.assertEqual([c['stage'] for c in fresh['chunks']],['completed','pending'])
        self.assertEqual(fresh['attempts'][0]['stage'],'interrupted')
        self.assertEqual(fresh['attempts'][0]['analysis_dir'],'/old-evidence')

    def test_tampered_completed_output_not_counted(self):
        r=self.s.queue_full(self.source(),30,0);self.mark_completed(r,[0])
        self.assertTrue(self.s.full_run(r['id'])['full_video_analysis_completed'])
        (self.root/r['chunks'][0]['id']/'evidence.json').unlink()
        check=self.s.full_run(r['id'])
        self.assertEqual(check['actual_processed_seconds'],0)
        self.assertFalse(check['full_video_analysis_completed'])
        self.assertEqual(len(check['rejected_completed_chunks']),1)
        resumed=self.s.resume_full(r['id']);self.assertEqual(resumed['chunks'][0]['stage'],'pending')
    def test_worker_can_restart_in_same_process(self):
        self.s.start();self.assertTrue(self.s.thread.is_alive());self.s.stop()
        self.s.start();self.assertTrue(self.s.thread.is_alive());self.s.stop()
    def test_union_does_not_mutate_transcribed_chunk_classification(self):
        r=self.s.queue_full(self.source(),12,3);self.mark_completed(r,[0,1,2])
        result=self.s.full_run(r['id'])
        self.assertEqual(result['processed_intervals'],[[0.,30.]])
        self.assertEqual(result['transcribed_processed_intervals'],[[0.,12.],[9.,21.],[18.,30.]])
        self.assertIsNone(result['native_audio_sample_coverage_verified'])
