"""Actual user API review lifecycle, concurrency, frozen audit and reanalysis."""
import copy,json,sys,unittest,hashlib,base64
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_workflow_fixes import WorkflowFixture
from test_release_evidence import result
from web.database import get_db
from web import config
from web.services.analysis_contract import AnalysisResult
from web.services.analysis_tasks import AnalysisTaskManager
from fastapi.testclient import TestClient
from web.app import app

class ReviewWorkflowTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp();self.client=TestClient(app)
        self.raw=result();self.raw['score_card'].pop('release_phase_evidence')
        self.store(self.raw)
        with get_db() as c:
            c.execute("INSERT INTO labels(id,stock_id,dl_grade,verdict,reason,created_at,updated_at) VALUES ('gt','s','S','0.5R做','保留原GT','old','old')")
            self.gt=dict(c.execute("SELECT * FROM labels WHERE id='gt'").fetchone())

    def store(self,raw):
        r=AnalysisResult.model_validate(raw).model_dump()
        with get_db() as c:
            c.execute('''UPDATE stocks SET score_card_json=?,dl_grade=?,pt_grade=?,lk_grade=?,sf_grade=?,ty_grade=?,dn_grade=?,
                         position_size=?,last_price=?,kline_end_time=? WHERE id='s' ''',
                (json.dumps(r['score_card']),*[r['grades'][d] for d in ('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade')],r['position_size'],r['last_price'],r['last_data_time']))

    def payload(self,state='verified'):
        d=self.client.get('/api/stocks/s/release-review').json()
        return dict(input_sha256=d['input_evidence']['sha256'],event_id=d['event_id'],expected_review_id=d['last_review_id'],
            state=state,reviewer='人工测试复核人',source_ref='合成API测试，非老师GT',note='检查时序',
            intervals={name:dict(start_bar=a,end_bar=b) for name,a,b in [('release',20,49),('adjustment',50,147),('ty_at_adjustment_end',144,147)]})

    def saved(self,state='verified'):
        p=self.payload(state);r=self.client.post('/api/stocks/s/release-review',json=p)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()['review_id']

    def advice(self):return self.client.get('/api/stocks/s').json()['decision']['analysis']['recommendation']

    def reanalyze(self,raw):
        config.CHARTS_DIR.mkdir(parents=True,exist_ok=True)
        chart=config.CHARTS_DIR/'test.png';chart.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nQAAAABJRU5ErkJggg=='))
        r={**copy.deepcopy(raw),'chart_path':str(chart)}
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:r)
        try:
            with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
                b=manager.submit(['s'],start_worker=False);manager.run_task(b['task_ids'][0])
            self.assertEqual(self.stock()['status'],'completed',self.stock()['error_message'])
        finally:manager.shutdown()

    def test_pending_verify_reanalyze_reject_revoke_preserves_GT_and_audit(self):
        self.saved('pending');rid=self.saved()
        review=self.client.get('/api/stocks/s/release-review').json()
        self.assertEqual(review['review']['status'],'verified');self.assertEqual(self.advice(),'等待')
        self.reanalyze(self.raw)
        self.assertEqual(self.client.get('/api/stocks/s/release-review').json()['review']['status'],'verified')
        self.assertEqual(self.advice(),'等待')  # Shape approval is never a risk allowance.
        self.saved('rejected');self.assertEqual(self.advice(),'不做')
        self.reanalyze(self.raw);self.assertEqual(self.advice(),'不做')
        self.saved('pending');self.assertEqual(self.advice(),'等待')
        self.saved();self.saved('revoked');self.reanalyze(self.raw)
        review=self.client.get('/api/stocks/s/release-review').json()
        self.assertEqual(review['last_state'],'revoked');self.assertEqual(review['review']['status'],'unverified')
        self.assertEqual(len(review['history']),6);self.assertEqual(self.advice(),'等待')
        audit=self.client.get('/api/stocks/s/release-review/'+rid+'/evidence').json()
        self.assertEqual(audit['state'],'verified');self.assertEqual(audit['input_evidence']['sha256'],self.payload()['input_sha256'])
        with get_db() as c:self.assertEqual(dict(c.execute("SELECT * FROM labels WHERE id='gt'").fetchone()),self.gt)

    def test_invalid_overlapping_and_mismatched_bounds_are_rejected_atomically(self):
        changes=[('release','end_bar',50),('adjustment','end_bar',148),('ty_at_adjustment_end','start_bar',143),('release','end_bar',200),('release','start_bar',60)]
        before=self.stock()
        for name,key,value in changes:
            payload=self.payload();payload['intervals'][name][key]=value
            self.assertEqual(self.client.post('/api/stocks/s/release-review',json=payload).status_code,422)
            self.assertEqual(self.stock(),before)
        self.assertEqual(self.client.get('/api/stocks/s/release-review').json()['history'],[])

    def test_stale_hash_revision_event_and_running_task_conflicts(self):
        stale=self.payload();self.saved()
        self.assertEqual(self.client.post('/api/stocks/s/release-review',json=stale).status_code,409)
        for field in ('input_sha256','event_id'):
            p=self.payload();p[field]='0'*64
            self.assertEqual(self.client.post('/api/stocks/s/release-review',json=p).status_code,409)
        with get_db() as c:c.execute("UPDATE stocks SET status='analyzing' WHERE id='s'")
        self.assertEqual(self.client.post('/api/stocks/s/release-review',json=self.payload()).status_code,409)

    def test_changed_input_requires_new_review_old_audit_input_is_frozen(self):
        rid=self.saved();original=self.client.get('/api/stocks/s/release-review/'+rid+'/evidence').json()
        raw=copy.deepcopy(self.raw);source=raw['score_card']['input_evidence'];source['dataset']['bars'][0]['Close']=99.5
        source['sha256']=hashlib.sha256(json.dumps(source['dataset'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        self.reanalyze(raw)
        d=self.client.get('/api/stocks/s/release-review').json()
        self.assertFalse(d['last_applies']);self.assertEqual(self.advice(),'等待')
        self.assertEqual(self.client.get('/api/stocks/s/release-review/'+rid+'/evidence').json(),original)
        self.assertEqual(self.client.post('/api/stocks/s/release-review',json=self.payload('revoked')).status_code,409)

    def test_review_reset_can_unlock_then_revoke_and_block_next_scan(self):
        raw=copy.deepcopy(self.raw);raw['grades']['sf_grade']='1st'
        raw['score_card']['release_phase_evidence']={'reset_required':True,'reset_episode_id':'old-episode','previous_release_data_time':raw['last_data_time']}
        raw['position_size']='1R';self.store(raw)
        p=self.payload();p['intervals']={'release':dict(start_bar=20,end_bar=49),'post_release_structure':dict(start_bar=50,end_bar=149)}
        self.assertEqual(self.client.post('/api/stocks/s/release-review',json=p).status_code,200)
        self.assertEqual(self.advice(),'1R')
        with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
        self.reanalyze(raw);self.assertEqual(self.advice(),'1R')
        self.saved('revoked');self.assertEqual(self.advice(),'等待')
        self.reanalyze(raw);self.assertEqual(self.advice(),'等待')
        with get_db() as c:
            scan=json.loads(c.execute("SELECT result_json FROM scan_results WHERE stock_id='s' ORDER BY rowid DESC LIMIT 1").fetchone()[0])
        detail=self.client.get('/api/stocks/s').json()
        self.assertEqual(scan['decision'],detail['decision'])
        self.assertFalse(detail['decision']['alert']['eligible'])

    def test_backup_restore_preserves_review_chart_and_historical_input(self):
        from scripts.backup import create_backup,restore_backup
        self.reanalyze(self.raw)
        rid=self.saved()
        chart=self.client.get('/api/stocks/s/release-review/'+rid+'/chart')
        self.assertEqual(chart.status_code,200)
        before=self.client.get('/api/stocks/s/release-review/'+rid+'/evidence').json()
        create_backup(Path(self.tmp.name)/'backup')
        restored=restore_backup(Path(self.tmp.name)/'backup',Path(self.tmp.name)/'restored')
        import sqlite3
        with sqlite3.connect(restored) as c:
            path,data=c.execute('SELECT chart_path,input_json FROM release_reviews WHERE id=?',(rid,)).fetchone()
        self.assertTrue(Path(path).is_relative_to((Path(self.tmp.name)/'restored').resolve()))
        self.assertEqual(Path(path).read_bytes(),chart.content)
        self.assertEqual(json.loads(data),before['input_evidence'])

if __name__=='__main__':unittest.main(verbosity=2)
