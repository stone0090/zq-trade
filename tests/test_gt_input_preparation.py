"""All GT backgrounds share one historical reanalysis and labeling workflow."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_workflow_fixes import WorkflowFixture
from web.app import app
from web.database import get_db
from web.services import gt_inputs
from web.services.gt_replay import frozen_frame,replay_availability
from web.services.analysis_tasks import AnalysisTaskManager,TaskConflict


class GTInputPreparationTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.client=TestClient(app)
        self.cutoff='2026-09-28 10:30:00'
        dates=pd.bdate_range(end='2026-09-25',periods=75)
        index=pd.to_datetime([str(day.date())+' '+hour for day in dates for hour in ('10:30:00','11:30:00','14:00:00','15:00:00')]+[self.cutoff])
        self.frame=pd.DataFrame({'Open':10.,'High':11.,'Low':9.,'Close':10.5,'Volume':100.},index=index)
        dataset={'symbol':'688023','market':'cn','period':'15m','cutoff':self.cutoff,'bars':[{'time':self.cutoff,'Open':10.,'High':11.,'Low':9.,'Close':10.5,'Volume':100.}]}
        digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with get_db() as conn:
            conn.execute("UPDATE stocks SET symbol='688023',market='cn',is_gt_sample=1,sample_purpose='holding',end_date=?,kline_end_time=?,score_card_json=? WHERE id='s'",(self.cutoff,self.cutoff,json.dumps({'input_evidence':{'dataset':dataset,'sha256':digest}})))
            conn.execute("INSERT INTO labels(id,stock_id,verdict,reason,created_at,updated_at) VALUES ('human','s','调整保护','原人工判断','2026-10-01','2026-10-01')")
        self.original=self.stock()

    def manager(self):
        from web import config
        return AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)

    def test_normal_analyze_endpoint_prepares_same_record_and_reuses_input(self):
        manager=self.manager()
        with patch.object(gt_inputs,'hourly_input',return_value=(self.frame.tail(300),{'kind':'test_hourly'})) as fetch,patch('web.routes.stocks.get_task_manager',return_value=manager),patch.object(manager,'start'):
            response=self.client.post('/api/stocks/s/analyze')
            self.assertEqual(response.status_code,202,response.text)
            with self.assertRaises(TaskConflict):manager.submit(['s'],start_worker=False)
        self.assertEqual(fetch.call_count,1)
        stock=self.stock()
        self.assertEqual(stock['id'],'s')
        self.assertEqual(stock['score_card_json'],self.original['score_card_json'])
        frame,evidence=frozen_frame(stock)
        self.assertEqual(len(frame),300);self.assertEqual(str(frame.index[-1]),self.cutoff)
        with get_db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM stocks').fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT verdict,reason FROM labels WHERE stock_id='s'").fetchone()[:],('调整保护','原人工判断'))
        detail=self.client.get('/api/stocks/s').json()
        self.assertTrue(detail['reanalysis_available'])
        self.assertNotIn('six_dimension_context',detail)
        html=self.client.get('/stocks/s').text
        for forbidden in ('six-dimensions','six-reference-context','持仓样本不填写','持仓复盘 · 可做六维参考'):
            self.assertNotIn(forbidden,html)
        self.assertIn('重新分析',html)
        self.assertIn('AI 标注',html)
        self.assertIn('结果存疑',html)
        self.assertEqual(self.client.post('/api/stocks/s/six-dimensions').status_code,404)

    def test_background_does_not_change_replay_or_manual_ratings(self):
        with patch.object(gt_inputs,'hourly_input',return_value=(self.frame.tail(300),{'kind':'test'})):
            gt_inputs.prepare(self.original)
        for purpose in ('entry','holding'):
            with self.subTest(purpose=purpose):
                stock={**self.original,'sample_purpose':purpose}
                self.assertTrue(replay_availability(stock)[0])
                self.assertEqual(len(frozen_frame(stock)[0]),300)
        response=self.client.put('/api/stocks/s/label',json={'dl_grade':'S','pt_grade':'A','verdict':'调整保护','reason':'人工复核'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.client.get('/api/stocks/s').json()['dl_grade'],'S')

    def test_bad_data_and_corrupt_evidence_do_not_modify_original(self):
        for frame in (self.frame.tail(20),self.frame.iloc[:-1],self.frame.set_axis(self.frame.index+pd.Timedelta(minutes=15))):
            with self.subTest(last=str(frame.index[-1])):
                with self.assertRaises(ValueError):gt_inputs._checked_hourly(frame,self.original)
        corrupt=json.loads(self.original['score_card_json']);corrupt['input_evidence']['sha256']='broken'
        with self.assertRaisesRegex(ValueError,'校验失败'):
            gt_inputs.prepare({**self.original,'score_card_json':json.dumps(corrupt)})
        with patch.object(gt_inputs,'hourly_input',side_effect=ValueError('小时数据不足')):
            with self.assertRaisesRegex(TaskConflict,'小时数据不足'):self.manager().submit(['s'],start_worker=False)
        self.assertEqual(self.stock(),self.original)
        with get_db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM gt_analysis_inputs').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM analysis_tasks').fetchone()[0],0)

    def test_failed_worker_preserves_original_chart_result_and_labels(self):
        manager=self.manager()
        with patch.object(gt_inputs,'hourly_input',return_value=(self.frame.tail(300),{'kind':'test'})):
            batch=manager.submit(['s'],start_worker=False)
        with patch('web.services.analysis._rule_analyze_stock',side_effect=RuntimeError('test failed analysis')):
            manager.run_task(batch['task_ids'][0])
        stock=self.stock()
        for key in ('score_card_json','chart_path','kline_end_time'):
            self.assertEqual(stock[key],self.original[key])
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT reason FROM labels WHERE stock_id='s'").fetchone()[0],'原人工判断')

    def test_input_revision_is_bound_to_original_hash_and_cutoff(self):
        with patch.object(gt_inputs,'hourly_input',return_value=(self.frame.tail(300),{'kind':'test'})):
            gt_inputs.prepare(self.original)
        _,evidence=frozen_frame(self.original)
        original_sha=json.loads(self.original['score_card_json'])['input_evidence']['sha256']
        self.assertTrue(gt_inputs.verifies_revision(self.original,original_sha,evidence['sha256']))
        self.assertFalse(gt_inputs.verifies_revision(self.original,'wrong',evidence['sha256']))
        changed={**self.original,'kline_end_time':'2026-09-28 11:30:00'}
        self.assertFalse(gt_inputs.verifies_revision(changed,original_sha,evidence['sha256']))
        self.assertFalse(replay_availability(changed)[0])

    def test_future_plan_source_review_does_not_disable_program_reanalysis(self):
        from web.services.gt_context import save_review, checked_context
        review=dict(schema='gt-context-review-v1',stock_id='s',symbol='688023',market='cn',
                    origin='weekly_teacher',direction='long',time_status='pending',
                    review_status='future_plan_no_actual_entry')
        with get_db() as conn:
            save_review(conn,review)
            before=conn.execute("SELECT review_json FROM gt_context_reviews WHERE stock_id='s'").fetchone()[0]
        with patch.object(gt_inputs,'hourly_input',return_value=(self.frame.tail(300),{'kind':'test'})):
            gt_inputs.prepare(self.original)
        self.assertTrue(replay_availability(self.original)[0])
        with self.assertRaisesRegex(ValueError,'未来观察计划'):
            checked_context(self.original)
        manager=self.manager()
        batch=manager.submit(['s'],start_worker=False)
        self.assertEqual(batch['total'],1)
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT review_json FROM gt_context_reviews WHERE stock_id='s'").fetchone()[0],before)
            self.assertEqual(conn.execute("SELECT verdict,reason FROM labels WHERE stock_id='s'").fetchone()[:],('调整保护','原人工判断'))

    def test_legacy_us_input_uses_exact_cached_window_without_relabeling_bar_times(self):
        cache=Path(self.tmp.name)/'legacy_hourly.csv'
        frame=self.frame.tail(150)
        frame.to_csv(cache)
        stock={**self.original,'symbol':'AAPL','market':'us',
               'score_card_json':json.dumps({'data_start':str(frame.index[0]),'total_klines':len(frame)})}
        with patch('core.data.fetcher._cache_path',return_value=cache),patch('core.data.fetcher._fetch_via_sina') as remote:
            self.assertTrue(gt_inputs.preparation_availability(stock)[0])
            actual,source=gt_inputs.hourly_input(stock)
            pd.testing.assert_frame_equal(actual,frame.astype(float))
            self.assertEqual(source['bar_time_convention'],'provider_hourly_timestamp')
            self.assertFalse(source['original_prices_verified'])
            remote.assert_not_called()
            frame.iloc[:-1].to_csv(cache)
            self.assertFalse(gt_inputs.preparation_availability(stock)[0])

    def test_teacher_short_does_not_fix_or_block_program_direction(self):
        from web.services.gt_context import save_review
        with get_db() as conn:
            save_review(conn,dict(schema='gt-context-review-v1',stock_id='s',symbol='688023',
                                 market='cn',origin='weekly_teacher',direction='short'))
        with patch.object(gt_inputs,'hourly_input',return_value=(self.frame.tail(300),{'kind':'test'})):
            gt_inputs.prepare(self.original)
        self.assertTrue(replay_availability(self.original)[0])
        from web.services.gt_replay import replay_direction
        self.assertEqual(replay_direction(self.original),'auto')
        self.assertTrue(gt_inputs.preparation_availability(self.original)[0])

if __name__=='__main__':unittest.main()
