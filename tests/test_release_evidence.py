"""Evidence identity, temporal guards and cross-scan reset retention."""
import copy,hashlib,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.services.analysis_contract import AnalysisResult,DIMENSIONS
from web.services.analysis_tasks import AnalysisTaskManager
from web.database import get_db
from core.decision import decision_for_result
from fastapi.testclient import TestClient
from web.app import app


def result(sf='2nd'):
    import pandas as pd
    bars=[{'id':i,'time':str(t),'Open':100.,'High':101.,'Low':99.,'Close':100.,'Volume':1000.}
          for i,t in enumerate(pd.date_range('2026-09-01',periods=150,freq='h'))]
    dataset={'symbol':'AAPL','market':'us','period':'1h','bars':bars,'cutoff':bars[-1]['time']}
    digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    card={'input_evidence':{'dataset':dataset,'sha256':digest},
          'analysis_direction':'long', 'total_klines':150,
          'ty_result':{'passed':True,'pending':False,'squeeze_start_idx':144,
                       'squeeze_end_idx':147,'squeeze_length':4},
          'dn_result':{'pending':False,'direction':'bullish','trigger_idx':148,
                       'merged_count':1},
          'dl_result':{'structure_start_idx':50,'structure_end_idx':149}}
    def interval(start,end):return dict(start_bar=start,end_bar=end,status='verified',source_ref='synthetic-test-review',reviewer='test-reviewer')
    card['release_phase_evidence']={'input_sha256':digest,'release':interval(20,49),
        'adjustment':interval(50,147),'ty_at_adjustment_end':interval(144,147),
        'post_release_structure':interval(50,149)}
    card['release_phase_evidence']['reset_episode_id']='synthetic-episode'
    card['release_phase_evidence']['release']['episode_id']='synthetic-episode'
    return {'direction':'long','score_card':card,'grades':dict(zip(DIMENSIONS,['S','A','S',sf,'A','S'])),
            'position_size':'0.5R' if sf=='2nd' else '1R', 'market':'us','last_price':100,'last_data_time':dataset['cutoff']}

class ReleaseEvidenceTests(unittest.TestCase):
    def test_missing_second_evidence_denies_every_backend_open_amount(self):
        for engine in ('rules','vision_stub'):
            for advice in ('1R','0.5R'):
                raw=result();raw['engine']=engine;raw['position_size']=advice
                raw['score_card'].pop('release_phase_evidence')
                raw['score_card']['analysis_strategy_version']='legacy-analysis-position-v1'
                r=AnalysisResult.model_validate(raw)
                self.assertEqual(r.position_size,'等待');self.assertFalse(r.decision['alert']['eligible'])
                self.assertTrue(r.decision['analysis']['release_review']['manual_review_required'])

    def test_verified_second_shape_does_not_invent_risk_allowance(self):
        r=AnalysisResult.model_validate(result())
        self.assertEqual(r.decision['analysis']['release_review']['status'],'verified')
        self.assertEqual(r.position_size,'等待');self.assertIn('仓位',r.score_card['position_reason'])

    def test_invalid_identity_source_and_time_order_fail_closed(self):
        mutations=[lambda p:p.update(input_sha256='bad'),lambda p:p['release'].update(reviewer=''),
            lambda p:p['adjustment'].update(start_bar=49),lambda p:p['ty_at_adjustment_end'].update(end_bar=146),
            lambda p:p['adjustment'].update(end_bar=149),lambda p:p['release'].update(start_bar=True),
            lambda p:p['ty_at_adjustment_end'].update(start_bar=143)]
        for mutate in mutations:
            raw=result();mutate(raw['score_card']['release_phase_evidence'])
            self.assertEqual(AnalysisResult.model_validate(raw).decision['analysis']['release_review']['status'],'unverified')
        raw=result();raw['score_card']['input_evidence']['dataset']['bars'][0]['Close']=999
        self.assertEqual(AnalysisResult.model_validate(raw).decision['analysis']['release_review']['status'],'unverified')

    def test_reset_only_counts_post_release_structure_and_denies_alert(self):
        for start in (40,61,59):
            raw=result('1st');phase=raw['score_card']['release_phase_evidence'];phase['reset_required']=True
            phase['post_release_structure']['start_bar']=start
            raw['score_card']['dl_result']['structure_start_idx']=start
            r=AnalysisResult.model_validate(raw)
            self.assertEqual(r.position_size,'等待');self.assertFalse(r.decision['alert']['eligible'])
        raw=result('1st');raw['score_card']['release_phase_evidence']['reset_required']=True
        r=AnalysisResult.model_validate(raw)
        self.assertEqual(r.position_size,'1R');self.assertTrue(r.decision['alert']['eligible'])
        raw['score_card']['release_phase_evidence']['release']['episode_id']='different-episode'
        r=AnalysisResult.model_validate(raw)
        self.assertEqual(r.position_size,'等待');self.assertFalse(r.decision['alert']['eligible'])
        raw=result('3rd');r=AnalysisResult.model_validate(raw)
        self.assertEqual(r.position_size,'不做');self.assertFalse(r.decision['alert']['eligible'])
        raw['grades']['dn_grade']='待定'
        self.assertEqual(AnalysisResult.model_validate(raw).position_size,'不做')
        raw=result('1st');raw['grades']['dn_grade']='待定'
        raw['score_card']['release_phase_evidence']['reset_required']=True
        raw['score_card']['dn_result']['trigger_idx']=-1
        r=AnalysisResult.model_validate(raw)
        self.assertEqual(r.decision['analysis']['release_review']['status'],'verified')
        self.assertEqual(r.position_size,'等待')

    def test_historical_second_advice_remains_read_only(self):
        raw=result();raw['score_card']['analysis_strategy_version']='standard-required-conditions-v2'
        self.assertEqual(decision_for_result(raw,historical=True)['analysis']['recommendation'],'0.5R')
        self.assertEqual(decision_for_result(raw)['analysis']['recommendation'],'等待')

class ReleasePipelineTests(WorkflowFixture,unittest.TestCase):
    def test_live_third_to_first_requires_reset_and_GT_cutoffs_are_independent(self):
        with get_db() as c:c.execute("UPDATE stocks SET end_date=NULL,monitoring_state='enabled' WHERE id='s'")
        raw=result('3rd');raw['score_card'].pop('release_phase_evidence')
        import base64
        config.CHARTS_DIR.mkdir(parents=True,exist_ok=True)
        chart=config.CHARTS_DIR/'synthetic-evidence.png'
        chart.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nQAAAABJRU5ErkJggg=='))
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,
                                   analyze=lambda *a:{**copy.deepcopy(raw),'chart_path':str(chart)})
        try:
            with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
                self.assertEqual(self.stock()['sf_grade'],'3rd')
                raw=result('1st');raw['score_card'].pop('release_phase_evidence')
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
            client=TestClient(app);detail=client.get('/api/stocks/s').json()
            self.assertEqual(detail['position_size'],'等待');self.assertFalse(detail['decision']['alert']['eligible'])
            self.assertTrue(detail['decision']['analysis']['release_review']['reset_required'])
            with get_db() as c:
                scan=json.loads(c.execute("SELECT result_json FROM scan_results WHERE stock_id='s' ORDER BY rowid DESC LIMIT 1").fetchone()[0])
                self.assertEqual(scan['decision'],detail['decision'])
            # Once this episode has a verified post-release structure, later
            # live scans do not become permanently locked by the old episode.
            raw=result('1st')
            raw['score_card']['release_phase_evidence']['release']['episode_id']=detail['decision']['analysis']['release_review']['evidence']['reset_episode_id']
            with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
                self.assertEqual(client.get('/api/stocks/s').json()['decision']['analysis']['recommendation'],'1R')
                raw=result('1st');raw['score_card'].pop('release_phase_evidence')
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
                self.assertEqual(client.get('/api/stocks/s').json()['decision']['analysis']['recommendation'],'1R')
            # A date-specific annotation also never inherits a live lock.
            with get_db() as c:
                c.execute("UPDATE stocks SET sf_grade='3rd' WHERE id='s'")
                c.execute("UPDATE stocks SET end_date='2026-10-01 15:30' WHERE id='s'")
            batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
            self.assertIsNone(client.get('/api/stocks/s').json()['decision'])
            self.assertEqual(self.stock()['position_size'],'1R')
            self.assertEqual(json.loads(self.stock()['score_card_json'])['decision']['analysis']['recommendation'],'1R')
        finally:manager.shutdown()

if __name__=='__main__':unittest.main(verbosity=2)
