"""GT reanalysis uses the actual candle and cannot advance the sample."""
import base64
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services.analysis_tasks import AnalysisTaskManager

class GTTimeAnchorTests(WorkflowFixture,unittest.TestCase):
    def run_analysis(self,returned_time):
        config.CHARTS_DIR.mkdir()
        chart=config.CHARTS_DIR/'result.png'
        chart.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jfl8AAAAASUVORK5CYII='))
        with get_db() as c:c.execute("UPDATE stocks SET end_date='2026-03-10',chart_path=? WHERE id='s'",(str(chart),))
        captured=[]
        def analyze(symbol,cutoff,directory):
            captured.append(cutoff)
            return {'score_card':{},'grades':dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),('S','A','A','1st','A','A'))),'market':'us','last_price':100,'last_data_time':returned_time,'chart_path':str(chart),'conclusion':'测试','engine':'rules','schema_version':1}
        manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=analyze)
        batch=manager.submit(['s'],start_worker=False)
        manager._queue.get_nowait();manager.run_task(batch['task_ids'][0]);manager._queue.task_done();manager.shutdown()
        return captured
    def test_reanalysis_uses_actual_candle_not_requested_date(self):
        self.assertEqual(self.run_analysis('2026-03-09 15:30:00'),['2026-03-09 15:30:00'])
        self.assertEqual(self.stock()['status'],'completed')
        self.assertEqual(self.stock()['kline_end_time'],'2026-03-09 15:30:00')
    def test_changed_candle_cannot_replace_gt(self):
        self.run_analysis('2026-03-10 15:30:00')
        self.assertEqual(self.stock()['status'],'error')
        self.assertEqual(self.stock()['kline_end_time'],'2026-03-09 15:30:00')
        self.assertIn('与GT样本不一致',self.stock()['error_message'])
