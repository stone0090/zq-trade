"""Regression for strategy separation, backend tampering and frozen GT evidence."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_workflow_fixes import WorkflowFixture
from core.decision import STANDARD_ANALYSIS_VERSION
from web import config
from web.database import get_db
from web.services.analysis_contract import AnalysisResult, DIMENSIONS
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.opportunities import classification
from fastapi.testclient import TestClient
from web.app import app


class DecisionTests(WorkflowFixture,unittest.TestCase):
    def test_import_detects_each_market_before_analysis(self):
        client=TestClient(app)
        request={'symbols':['AAPL','00700','600292'],'end_date':'2026-10-01 15:30'}
        result=client.post('/api/stocks/import',json=request)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()['imported'],3)
        with get_db() as c:
            markets={row['symbol']:row['market'] for row in c.execute("SELECT symbol,market FROM stocks WHERE id!='s'")}
        self.assertEqual(markets,{'AAPL':'us','00700':'hk','600292':'cn'})
        self.assertEqual(client.post('/api/stocks/import',json=request).json()['skipped'],3)

    def result(self):
        dataset={'period':'1h','cutoff':'2026-10-02 15:30:00','bars':[{'id':0,'time':'2026-10-02 15:30:00','Open':99,'High':101,'Low':98,'Close':100,'Volume':1000}]}
        encoded=json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        return {'direction':'long','score_card':{'position_reason':'旧半仓建议','input_evidence':{'dataset':dataset,'sha256':hashlib.sha256(encoded).hexdigest()}},
                'grades':dict(zip(DIMENSIONS,['S','A','S','2nd','A','S'])),
                'position_size':'0.5R','market':'us','last_price':100,'last_data_time':dataset['cutoff']}

    def test_half_risk_does_not_bypass_strict_alert_policy(self):
        r=AnalysisResult.model_validate(self.result()).model_dump()
        self.assertEqual(r['decision']['analysis']['recommendation'],'等待')
        self.assertEqual(classification(r),'none')
        self.assertFalse(r['decision']['alert']['eligibility']['watching'])
        self.assertTrue(r['decision']['analysis']['release_review']['manual_review_required'])
        self.assertEqual(r['score_card']['decision'],r['decision'])
        self.assertIn('SF不是1st',r['decision']['alert']['unmet_conditions'])

    def test_backend_cannot_inject_trade_or_implement_intent_via_standard(self):
        r=self.result();r['grades']['dl_grade']='C';r['decision']={'alert':{'classification':'trade'}}
        self.assertEqual(AnalysisResult.model_validate(r).decision['alert']['classification'],'none')
        r=self.result();r['grades']['sf_grade']='1st';r['mode']='intent'
        self.assertFalse(AnalysisResult.model_validate(r).decision['alert']['eligible'])
        self.assertEqual(classification(r),'none')

    def test_pipeline_freezes_input_and_api_does_not_mix_manual_GT(self):
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:self.result())
        try:
            with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
            self.assertEqual(self.stock()['status'],'completed')
            client=TestClient(app)
            # Manual grades are displayed on annotation records, not universe rows.
            with get_db() as c:c.execute("UPDATE stocks SET watch_status='none',end_date=kline_end_time WHERE id='s'")
            self.assertEqual(client.put('/api/stocks/s/label',json={'dl_grade':'C','reason':'人工意见独立'}).status_code,200)
            detail=client.get('/api/stocks/s').json()
            self.assertEqual(detail['dl_grade'],'C')
            self.assertIsNone(detail['decision'])
            self.assertEqual(self.stock()['dl_grade'],'S')
            self.assertEqual(json.loads(self.stock()['score_card_json'])['decision']['grades']['dl_grade'],'S')
            raw=client.get('/api/stocks/s/evidence').json()
            self.assertTrue(raw['frozen'])
            self.assertEqual(raw['input_evidence']['dataset']['bars'][0]['Close'],100)
            # A later live-cache change cannot change the already saved evidence.
            with get_db() as c:c.execute("UPDATE stocks SET last_price=999 WHERE id='s'")
            self.assertEqual(client.get('/api/stocks/s/evidence').json()['input_evidence'],raw['input_evidence'])
            with get_db() as c:
                card=json.loads(c.execute("SELECT score_card_json FROM stocks WHERE id='s'").fetchone()[0])
                card['input_evidence']['dataset']['bars'][0]['Close']=999
                c.execute("UPDATE stocks SET score_card_json=? WHERE id='s'",(json.dumps(card),))
            self.assertEqual(client.get('/api/stocks/s/evidence').status_code,409)
        finally:manager.shutdown()

    def test_historical_record_is_not_reconstructed_or_rewritten(self):
        client=TestClient(app);before=self.stock()
        self.assertFalse(client.get('/api/stocks/s/evidence').json()['frozen'])
        self.assertEqual(self.stock(),before)
        self.assertEqual(client.get('/api/stocks/missing/evidence').status_code,404)

    def test_historical_replay_keeps_legacy_policy_new_model_analysis_does_not(self):
        client=TestClient(app)
        with get_db() as c:
            c.execute("UPDATE stocks SET score_card_json='{}',position_size='0.5R',dl_grade='S',pt_grade='A',lk_grade='C',sf_grade='1st',ty_grade='A',dn_grade='S' WHERE id='s'")
        old=self.stock();historic=client.get('/api/stocks/s').json()
        self.assertEqual(historic['decision']['analysis']['strategy_version'],'legacy-analysis-position-v1')
        self.assertEqual(historic['decision']['analysis']['recommendation'],'0.5R')
        self.assertEqual(self.stock(),old)
        raw=self.result();raw['engine']='vision_stub';raw['grades']['lk_grade']='C'
        raw['score_card']['analysis_strategy_version']='legacy-analysis-position-v1'
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:raw)
        try:
            with patch('web.services.market_clock.validate_analysis_time',return_value='closed'):
                batch=manager.submit(['s'],start_worker=False);manager.run_task(batch['task_ids'][0])
            self.assertEqual(self.stock()['status'],'completed')
            fresh=client.get('/api/stocks/s').json()
            self.assertEqual(fresh['decision']['analysis']['recommendation'],'不做')
            self.assertEqual(fresh['decision']['analysis']['qualification_policy_version'],STANDARD_ANALYSIS_VERSION)
            self.assertEqual(self.stock()['position_size'],'不做')
        finally:manager.shutdown()


if __name__=='__main__':unittest.main(verbosity=2)
