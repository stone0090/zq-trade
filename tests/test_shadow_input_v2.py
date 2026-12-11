"""Targeted v2 failure tests. Synthetic source, zero generation/network."""
import copy,json,hashlib,unittest
from unittest.mock import patch
from test_shadow_scans import ShadowTests
from test_workflow_fixes import WorkflowFixture
import test_scanner as fixture
from web import config
from web.services.analysis_tasks import AnalysisTaskManager
from web.database import get_db
from web.services import shadow_scans as service,shadow_input_v2 as v2
from web.routes import shadow_scans as routes
from fastapi import FastAPI
from fastapi.testclient import TestClient

class V2Tests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        WorkflowFixture.setUp(self);config.CHARTS_DIR.mkdir();self.png=config.CHARTS_DIR/'source.png';self.png.write_bytes(fixture.PNG)
        self.dataset=dict(symbol='TEST',market='us',period='1h',cutoff='2026-10-02T19:30:00Z',bars=[dict(id=i,time=f'2026-10-02T{17+i}:30:00Z',Open=100,High=102,Low=99,Close=101,Volume=10) for i in range(3)])
        self.kind='trade';self.n=0
        with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
        self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=self.result)
        self.patches=[patch.object(config,'INTENT_RESEARCH_ENABLED',True),patch('web.services.analysis_tasks.get_task_manager',return_value=self.manager),patch('web.services.market_clock.validate_analysis_time',return_value='closed'),patch('web.services.market_clock.validate_data_time')]
        for p in self.patches:p.start()
    def tearDown(self):
        self.manager.shutdown()
        for p in reversed(self.patches):p.stop()
        WorkflowFixture.tearDown(self)
    result=ShadowTests.result
    submit=ShadowTests.submit
    rows=ShadowTests.rows
    def frozen(self):
        request=self.submit(directions=('long',))
        row=self.rows('research_scan_tasks')[0]
        return request,row,json.loads(row['input_json'])
    def test_images_are_separate_and_unknown_parent_blocks_readiness(self):
        _,row,p=self.frozen()
        self.assertEqual(row['input_version'],2)
        self.assertEqual(row['chart_png'],self.png.read_bytes())
        self.assertNotEqual(row['model_chart_png'],row['chart_png'])
        self.assertEqual(hashlib.sha256(row['model_chart_png']).hexdigest(),p['model_chart_sha256'])
        self.assertFalse(p['model_input_ready'])
        self.assertIn('parent_model_input_binding_missing',p['missing_evidence'])
        self.assertEqual(p['source_input_sha256'],service.digest(self.dataset))
    def test_direction_episode_version_and_model_image_tampering_rejected(self):
        _,row,p=self.frozen()
        for key,value in [('direction','short'),('setup_episode_id','swapped'),('policy_version','obsolete'),('model_chart_png',b'bad')]:
            changed=dict(row);changed[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):v2.verify(changed,p)
    def test_same_bars_swapped_parent_receipt_context_or_png_rejected(self):
        request,row,p=self.frozen()
        parent=self.rows('scan_results',"strategy_mode='standard'")[0]
        source=json.loads(parent['result_json']);source['source_result_id']=parent['id']
        with get_db() as c:
            dispatch=dict(c.execute('SELECT * FROM research_scan_dispatches WHERE id=?',(request['id'],)).fetchone())
            for field in ('market_data_provenance','scan_task_context'):
                changed=copy.deepcopy(source);changed['score_card'][field]={'forged':True}
                with self.subTest(field=field),self.assertRaises(ValueError):
                    v2.build(c,dispatch,changed,row['chart_png'],task_id='tamper',direction='long',algorithm_version=service.POLICY_VERSION)
            with self.assertRaises(ValueError):
                v2.build(c,dispatch,source,row['chart_png']+b'changed',task_id='tamper',direction='long',algorithm_version=service.POLICY_VERSION)
    def test_parent_frozen_artifact_mismatch_rejected(self):
        request,row,p=self.frozen()
        parent=self.rows('scan_results',"strategy_mode='standard'")[0]
        source=json.loads(parent['result_json']);source['source_result_id']=parent['id']
        directory=config.CHARTS_DIR/'forged';directory.mkdir()
        (directory/'input.json').write_text(json.dumps({'input_sha256':'forged'}))
        source['score_card']['joint_judgement']={'input_binding':{'input_sha256':'forged'},'artifact_directory':str(directory)}
        persisted=copy.deepcopy(source);persisted.pop('source_result_id')
        with get_db() as c:
            c.execute('UPDATE scan_results SET result_json=? WHERE id=?',(json.dumps(persisted),parent['id']))
            dispatch=dict(c.execute('SELECT * FROM research_scan_dispatches WHERE id=?',(request['id'],)).fetchone())
            with self.assertRaisesRegex(ValueError,'父冻结公开输入SHA'):
                v2.build(c,dispatch,source,row['chart_png'],task_id='forged',direction='long',algorithm_version=service.POLICY_VERSION)
    def test_clean_renderer_has_empty_rating_card(self):
        from web.services.vision_backend import render_clean_png
        from core.report import chart
        original=chart._build_chart;seen=[]
        def inspect(frame,card):
            seen.append(card)
            for dim in ('dl','pt','lk','sf','ty','dn'):self.assertIsNone(getattr(card,dim+'_result'))
            self.assertEqual(card.overall_grade,'')
            self.assertEqual(card.conclusion_lines,[])
            return original(frame,card)
        with patch.object(chart,'_build_chart',side_effect=inspect):render_clean_png(self.result(),'TEST')
        self.assertEqual(len(seen),1)
    def test_cancel_during_compute_preserved_and_no_result_published(self):
        request,row,p=self.frozen();before=len(self.rows('scan_results'))
        with get_db() as c:
            c.execute("UPDATE research_scan_tasks SET state='queued',result_id=NULL WHERE id=?",(row['id'],))
            c.execute("UPDATE research_scan_dispatches SET state='frozen' WHERE id=?",(request['id'],))
        original=service.observations
        def cancelled(*args):
            with get_db() as c:c.execute("UPDATE research_scan_tasks SET state='cancelled' WHERE id=?",(row['id'],))
            return original(*args)
        with patch.object(service,'observations',side_effect=cancelled):service.run_dispatch(request['id'])
        self.assertEqual(self.rows('research_scan_tasks')[0]['state'],'cancelled')
        self.assertEqual(len(self.rows('scan_results')),before)
        self.assertEqual(service.view(request['id'])['state'],'failed')
    def test_actual_api_input_and_model_chart_integrity(self):
        _,row,p=self.frozen();app=FastAPI();app.include_router(routes.router)
        with TestClient(app) as client:
            url='/api/research/scan-tasks/'+row['id']
            self.assertEqual(client.get(url+'/input').status_code,200)
            image=client.get(url+'/model-chart');self.assertEqual(image.status_code,200)
            self.assertEqual(image.content,row['model_chart_png'])
            with get_db() as c:c.execute('UPDATE research_scan_tasks SET input_json=? WHERE id=?',(json.dumps(p|{'direction':'short'}),row['id']))
            self.assertEqual(client.get(url+'/input').status_code,409)
            with get_db() as c:
                c.execute('UPDATE research_scan_tasks SET input_json=? WHERE id=?',(row['input_json'],row['id']))
                c.execute('UPDATE research_scan_tasks SET model_chart_png=? WHERE id=?',(b'bad',row['id']))
            self.assertEqual(client.get(url+'/model-chart').status_code,409)
    def test_original_v1_schema_migration_preserves_bytes(self):
        import sqlite3
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        c.execute('CREATE TABLE research_scan_tasks(id TEXT PRIMARY KEY,input_json TEXT,input_sha256 TEXT,chart_png BLOB,chart_sha256 TEXT)')
        old_json='{"legacy":"unchanged"}';old_png=self.png.read_bytes()
        c.execute('INSERT INTO research_scan_tasks VALUES(?,?,?,?,?)',('legacy',old_json,service.digest(json.loads(old_json)),old_png,hashlib.sha256(old_png).hexdigest()))
        service.migrate(c)
        row=dict(c.execute('SELECT * FROM research_scan_tasks').fetchone())
        self.assertEqual(row['input_json'],old_json);self.assertEqual(row['chart_png'],old_png)
        self.assertEqual(row['input_version'],1);self.assertIsNone(row['model_chart_png']);self.assertIsNone(row['model_chart_sha256'])
        c.close()
    def test_history_migration_leaves_input_and_original_png_unchanged(self):
        _,row,_=self.frozen()
        with get_db() as c:
            c.execute('UPDATE research_scan_tasks SET input_version=1,model_chart_png=NULL,model_chart_sha256=NULL WHERE id=?',(row['id'],))
            before=dict(c.execute('SELECT * FROM research_scan_tasks WHERE id=?',(row['id'],)).fetchone());service.migrate(c)
            after=dict(c.execute('SELECT * FROM research_scan_tasks WHERE id=?',(row['id'],)).fetchone())
        self.assertEqual(before,after)
        app=FastAPI();app.include_router(routes.router)
        with TestClient(app) as client:self.assertEqual(client.get('/api/research/scan-tasks/'+row['id']+'/model-chart').status_code,404)

if __name__=='__main__':unittest.main()
