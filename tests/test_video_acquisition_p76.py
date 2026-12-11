"""No real video downloads: existing companion contract, synthetic decode, actual API."""
import json,os,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web.services.video_research import VideoStore
from web.services import video_acquisition as acquisition,chartplayers_bridge as bridge
from web.routes.video_acquisition import router
from test_chartplayers_bridge_p51 import BridgeTests

class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.component_root=self.root/'component';self.component_root.mkdir()
        self.store=VideoStore(self.root/'web.db',self.root/'managed')
        self.url='https://www.chartplayers.com/detail?video_id=P51test'
        self.row=dict(video_id='P51test',page_url=self.url,source_kind='weekly_video',date='2026-10-03',queue_order=0,status='blocked',capture_count=1,path=None,last_response_diagnostics={'http_status':200,'response_bytes':913,'signed_url':'secret-must-not-escape'})
        self.write_state()
        for p in [patch.dict(os.environ,{'ZQ_CHARTPLAYERS_ROOT':str(self.component_root)}),patch.object(bridge,'online',return_value=True),patch('web.routes.video_acquisition.store',return_value=self.store),patch('requests.sessions.Session.request',side_effect=AssertionError('no network'))]:p.start();self.addCleanup(p.stop)
        self.app=FastAPI();self.app.include_router(router);self.client=TestClient(self.app);self.addCleanup(self.client.close)
    def write_state(self):
        (self.component_root/'download-state.json').write_text(json.dumps({'rows':[self.row]}))
    media=BridgeTests.media
    def mirror(self):
        r=self.client.post('/api/video-acquisition/mirror',json={'source_ids':['P51test']})
        self.assertEqual(r.status_code,200,r.text);return r.json()['items'][0]['id']
    def test_catalog_actual_contract_is_readonly_and_redacted(self):
        before=(self.component_root/'download-state.json').read_bytes()
        r=self.client.get('/api/video-acquisition');self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['items'][0]['status'],'blocked');self.assertNotIn('secret-must-not-escape',r.text)
        self.assertIn(str(self.root/'managed'),r.text);self.assertEqual(self.store.list(),[])
        self.assertEqual(before,(self.component_root/'download-state.json').read_bytes())
    def test_mirror_existing_blocked_no_register_no_download(self):
        before=(self.component_root/'download-state.json').read_bytes()
        with patch.object(bridge,'register_source',side_effect=AssertionError('no re-registration')):
            ident=self.mirror();self.assertEqual(self.mirror(),ident)
        self.assertEqual(self.store.get(ident)['stage'],'capture_blocked')
        self.assertFalse(self.store.tick());self.assertEqual(self.store.model_queue.list(),[])
        self.assertEqual(before,(self.component_root/'download-state.json').read_bytes())
        self.assertEqual(self.client.get(f'/api/video-acquisition/{ident}/file').status_code,400)
    def test_unknown_selection_and_conflict_do_not_insert(self):
        self.assertEqual(self.client.post('/api/video-acquisition/mirror',json={'source_ids':['absent']}).status_code,400)
        self.assertEqual(self.store.list(),[])
        with patch.object(bridge,'register_source',return_value={'state':'awaiting_capture','registered':False,'reason':'test'}):
            self.store.submit([self.url],'daily_video')
        self.assertEqual(self.client.post('/api/video-acquisition/mirror',json={'source_ids':['P51test']}).status_code,400)
        self.assertEqual(len(self.store.list()),1)
    def test_single_link_reuses_existing_registration_and_dedup(self):
        (self.component_root/'download-state.json').write_text(json.dumps({'rows':[]}))
        with patch.object(bridge,'register_source',return_value={'state':'awaiting_capture','registered':True,'reason':'local fixture'}) as register:
            r=self.client.post('/api/video-acquisition/link',json={'source':self.url,'source_kind':'weekly_video','source_date':'2026-10-03'})
            self.assertEqual(r.status_code,200);ident=r.json()['items'][0]['id']
            r=self.client.post('/api/video-acquisition/link',json={'source':self.url,'source_kind':'weekly_video'})
            self.assertEqual(r.json()['items'][0]['id'],ident);self.assertEqual(register.call_count,1)
        self.assertFalse(self.store.tick());self.assertEqual(self.store.model_queue.list(),[])
    def test_non_page_or_signed_credentials_rejected(self):
        for source in ('https://example.org/file.mp4',self.url+'&token=secret','https://user:password@www.chartplayers.com/detail?video_id=x'):
            self.assertEqual(self.client.post('/api/video-acquisition/link',json={'source':source}).status_code,400)
        self.assertEqual(self.store.list(),[])
    def test_saved_file_full_decode_readback_real_bytes_no_analysis(self):
        source=self.media();ident=self.mirror()
        r=self.client.post(f'/api/video-acquisition/{ident}/verify');self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(self.store.tick());row=self.store.get(ident);self.assertEqual(row['stage'],'indexed',row)
        r=self.client.get(f'/api/video-acquisition/{ident}/file');self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.content,source.read_bytes());self.assertIsNone(row['analysis_dir'])
        self.assertFalse(row['chartplayers']['semantic_review']);self.assertEqual(row['qualified_gt'],0)
        self.assertEqual(self.store.model_queue.list(),[])
        Path(row['path']).write_bytes(b'changed')
        self.assertEqual(self.client.get(f'/api/video-acquisition/{ident}/file').status_code,400)
    def test_raw_file_exists_or_capture_does_not_pass_decode(self):
        source=self.media();self.row['status']='downloaded_unverified';self.write_state();ident=self.mirror()
        self.assertEqual(self.client.post(f'/api/video-acquisition/{ident}/verify').status_code,400)
        self.assertEqual(self.client.get(f'/api/video-acquisition/{ident}/file').status_code,400)
    def test_local_import_then_full_decode_required_and_receipt_append_only(self):
        source=self.media()
        r=self.client.post('/api/video-acquisition/local',json={'source':str(source),'source_kind':'course_video'})
        self.assertEqual(r.status_code,200,r.text);ident=r.json()['items'][0]['id'];self.store.tick()
        self.assertEqual(self.client.get(f'/api/video-acquisition/{ident}/file').status_code,400)
        r=self.client.post(f'/api/video-acquisition/{ident}/verify-local');self.assertEqual(r.status_code,200,r.text)
        self.assertFalse(r.json()['source_completeness_verified']);self.assertFalse(r.json()['qualified_gt'])
        self.assertEqual(self.client.get(f'/api/video-acquisition/{ident}/file').content,source.read_bytes())
        self.assertTrue(self.client.get('/api/video-acquisition').json()['web_items'][0]['local_full_decode_reported'])
        with self.store.connect() as c:
            with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM acquisition_validations')
        self.assertEqual(self.store.model_queue.list(),[])
    def test_corrupt_queue_and_duplicates_are_not_partial_success(self):
        for rows in ([self.row,self.row],[{**self.row,'page_url':self.url+'&auth=secret'}]):
            (self.component_root/'download-state.json').write_text(json.dumps({'rows':rows}))
            data=self.client.get('/api/video-acquisition').json();self.assertEqual(data['items'],[]);self.assertIn('error',data)
    def test_new_page_serves_safe_acquisition_controls(self):
        r=self.client.get('/video-acquisition');self.assertEqual(r.status_code,200)
        self.assertIn('接入所选来源',r.text);self.assertIn('回读已校验文件',r.text)
        self.assertNotIn('model-review',r.text)
    def recorded_manifest(self):
        source=self.media()
        row=self.store.submit([str(source)],'weekly_video',True)[0];self.store.tick();row=self.store.get(row['id'])
        p=self.root/'mapping.json';d={'format':'recording-source-v1','source_url':self.url,'source_kind':'weekly_video',
            'acquisition_method':'authorized_obs_recording','fragments':[{'web_video_id':row['id'],
                'file_sha256':row['sha256'],'recording_closed':True,'time_mapping':[{'record_start_seconds':0,
                'record_end_seconds':1,'source_start_seconds':300,'source_end_seconds':302,'playback_speed':2}]}]}
        p.write_text(json.dumps(d));return p,d,row
    def test_recorded_source_time_offset_retained_without_source_completeness(self):
        p,d,row=self.recorded_manifest();before=Path(row['path']).read_bytes()
        r=self.client.post('/api/video-acquisition/associate-recording',json={'path':str(p)})
        self.assertEqual(r.status_code,200,r.text);a=r.json()
        self.assertEqual(a['fragments'][0]['time_mapping'][0]['source_start_seconds'],300)
        self.assertFalse(a['fragments'][0]['source_zero_equals_record_zero'])
        self.assertEqual(a['source_coverage_state'],'unknown');self.assertFalse(a['source_completeness_verified'])
        self.assertEqual(a['fragments'][0]['mapping_state'],'manual_unverified');self.assertFalse(a['qualified_gt'])
        self.assertEqual(Path(row['path']).read_bytes(),before)
        self.assertEqual(len(self.client.get('/api/video-acquisition').json()['recording_links']),1)
        with self.store.connect() as c:
            with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE acquisition_source_links SET receipt_json=?',('{}',))
    def test_active_recording_wrong_hash_bad_mapping_never_linked(self):
        p,d,row=self.recorded_manifest()
        for edit in ({'recording_closed':False},{'file_sha256':'0'*64},{'time_mapping':[None]}):
            altered=json.loads(json.dumps(d));altered['fragments'][0].update(edit);p.write_text(json.dumps(altered))
            r=self.client.post('/api/video-acquisition/associate-recording',json={'path':str(p)})
            self.assertEqual(r.status_code,400,r.text)
        self.assertEqual(acquisition.recording_links(self.store),[])
    def test_recorded_multi_fragment_mapping_stays_partial_unknown(self):
        p,d,row=self.recorded_manifest();source=Path(row['local_source']);other=source.with_name('tail.mp4');other.write_bytes(source.read_bytes())
        second=self.store.submit([str(other)],'weekly_video',True)[0];self.store.tick();second=self.store.get(second['id'])
        d['fragments'].append({'web_video_id':second['id'],'file_sha256':second['sha256'],'recording_closed':True,'time_mapping':[]});p.write_text(json.dumps(d))
        r=self.client.post('/api/video-acquisition/associate-recording',json={'path':str(p)});self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(r.json()['fragments']),2);self.assertEqual(r.json()['fragments'][1]['mapping_state'],'unknown')
        self.assertFalse(r.json()['source_completeness_verified'])
    def test_corrupt_old_blob_preserves_fresh_import_and_history(self):
        source=self.media();first=self.store.submit([str(source)],'weekly_video',True)[0];self.store.tick();first=self.store.get(first['id'])
        old=Path(first['path']);old.write_bytes(b'corrupt historical file')
        other=source.with_name('second-source.mp4');other.write_bytes(source.read_bytes())
        second=self.store.submit([str(other)],'weekly_video',True)[0];self.store.tick();second=self.store.get(second['id'])
        self.assertEqual(second['stage'],'indexed');self.assertNotEqual(second['path'],first['path'])
        self.assertEqual(bridge.sha_file(second['path']),second['sha256']);self.assertEqual(Path(second['path']).read_bytes(),source.read_bytes())
        self.assertEqual(old.read_bytes(),b'corrupt historical file');self.assertEqual(self.store.get(first['id'])['path'],first['path'])
        self.assertFalse(acquisition.reusable_blob(self.store,first['path'],first['sha256']))
    def test_file_outside_managed_owner_never_reused(self):
        source=self.media();first=self.store.submit([str(source)],'weekly_video',True)[0];self.store.tick();first=self.store.get(first['id'])
        # A legacy/tampered DB pointer to an external file cannot become an owned blob.
        self.store.update(first['id'],path=str(source))
        other=source.with_name('safe-second.mp4');other.write_bytes(source.read_bytes())
        second=self.store.submit([str(other)],'weekly_video',True)[0];self.store.tick();second=self.store.get(second['id'])
        self.assertNotEqual(second['path'],str(source));self.assertEqual(bridge.sha_file(second['path']),second['sha256'])
        self.assertEqual(Path(second['path']).parent,Path(second['root'])/second['id'])
    def test_new_target_directory_does_not_relocate_old_records(self):
        ident=self.mirror();old_root=self.store.get(ident)['root'];new=self.root/'new-managed'
        r=self.client.put('/api/video-acquisition/settings',json={'root':str(new)});self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.store.get(ident)['root'],old_root)
        self.assertEqual(self.client.get('/api/video-acquisition').json()['managed_root'],str(new.resolve()))
        self.assertEqual(self.client.put('/api/video-acquisition/settings',json={'root':'relative'}).status_code,400)
    def test_actual_313_queue_readonly_replay_date_contract(self):
        fixture=Path(__file__).parent/'fixtures/p76-real-queue.json';raw=fixture.read_bytes()
        (self.component_root/'download-state.json').write_bytes(raw)
        r=self.client.get('/api/video-acquisition');self.assertEqual(r.status_code,200)
        items=r.json()['items'];self.assertEqual(len(items),313)
        self.assertEqual(sum(x['source_kind']=='weekly_video' for x in items),53)
        self.assertEqual(sum(x['status']=='blocked' for x in items),2)
        self.assertEqual(sum(x['status']=='pending_capture' for x in items),311)
        row=next(x for x in items if ' ' in x['source_time_raw'])
        self.assertEqual(row['date'],row['source_time_raw'][:10]);self.assertEqual(row['source_time_zone'],'unknown')
        self.assertEqual((self.component_root/'download-state.json').read_bytes(),raw)
        with patch.object(bridge,'register_source',side_effect=AssertionError('no re-registration')):
            r=self.client.post('/api/video-acquisition/link',json={'source':row['page_url'],'source_kind':row['source_kind'],'source_date':row['date']})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(self.store.model_queue.list(),[])
    def test_offset_dates_and_one_bad_date_do_not_drop_valid_rows(self):
        rows=[self.row,{**self.row,'video_id':'other','page_url':'https://www.chartplayers.com/detail?video_id=other','date':'2026-09-26T17:30:00+08:00'},
              {**self.row,'video_id':'bad-date','page_url':'https://www.chartplayers.com/detail?video_id=bad-date','date':'not-a-date'}]
        (self.component_root/'download-state.json').write_text(json.dumps({'rows':rows}))
        items=self.client.get('/api/video-acquisition').json()['items'];self.assertEqual(len(items),3)
        self.assertEqual(items[1]['date'],'2026-09-26');self.assertNotEqual(items[1]['source_time_zone'],'unknown')
        self.assertIsNone(items[2]['date']);self.assertIn('source_date_issue',items[2])
    def test_declared_playback_speed_retained_separate_from_unknown_mapping(self):
        p,d,row=self.recorded_manifest();d['fragments'][0].update(declared_playback_speed=1,time_mapping=[]);p.write_text(json.dumps(d))
        r=self.client.post('/api/video-acquisition/associate-recording',json={'path':str(p)})
        self.assertEqual(r.status_code,200,r.text);fragment=r.json()['fragments'][0]
        self.assertEqual(fragment['declared_playback_speed'],1);self.assertFalse(fragment['playback_speed_verified'])
        self.assertEqual(fragment['mapping_state'],'unknown');self.assertFalse(fragment['source_zero_equals_record_zero'])
        for invalid in (0,-1,True,'1',float('nan'),float('inf')):
            d['fragments'][0]['declared_playback_speed']=invalid;p.write_text(json.dumps(d))
            self.assertEqual(self.client.post('/api/video-acquisition/associate-recording',json={'path':str(p)}).status_code,400)

if __name__=='__main__':unittest.main()
