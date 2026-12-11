"""Market-time edits use disposable data and never alter human GT labels."""
import copy
import json
import socket
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import pandas as pd
from fastapi.testclient import TestClient
from test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web.app import app
from web.services.market_time import digest
from web.services.gt_replay import frozen_frame,analyze_frozen_sample


class MarketTimeEditTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp();self.client=TestClient(app)
        self.stamps=pd.date_range('2026-03-01 10:30',periods=120,freq='h')
        bars=[dict(id=i,time=str(t),Open=100.+i*.01,High=101.+i*.01,Low=99.+i*.01,Close=100.5+i*.01,Volume=100.) for i,t in enumerate(self.stamps)]
        data=dict(symbol='TEST',market='us',period='1h',cutoff=str(self.stamps[-1]),bar_time_convention='provider_hourly_timestamp',bars=bars)
        self.ev=dict(dataset=data,sha256=digest(data))
        with get_db() as conn:
            conn.execute("UPDATE stocks SET is_gt_sample=1,end_date=?,kline_end_time=?,score_card_json=?,dl_grade='S',chart_path='old.png' WHERE id='s'",(data['cutoff'],data['cutoff'],json.dumps(dict(input_evidence=self.ev))))
            conn.execute("INSERT INTO labels(id,stock_id,dl_grade,reason,created_at,updated_at) VALUES('label','s','C','user reference','now','now')")
        self.label=self.get_label()
        blocker=patch.object(socket.socket,'connect',side_effect=AssertionError('no network'));blocker.start();self.addCleanup(blocker.stop)

    def get_label(self):
        with get_db() as c:return dict(c.execute("SELECT * FROM labels WHERE stock_id='s'").fetchone())

    def edit(self,time):
        return self.client.put('/api/stocks/s/market-time',json=dict(end_date=str(time)))

    def test_earlier_time_is_real_prefix_and_reanalysis_uses_it(self):
        r=self.edit(self.stamps[95]);self.assertEqual(r.status_code,200,r.text)
        stock=self.stock();self.assertEqual(stock['status'],'pending');self.assertIsNone(stock['chart_path']);self.assertIsNone(stock['analyzed_at']);self.assertIsNone(stock['dl_grade'])
        frame,ev=frozen_frame(stock);self.assertEqual(len(frame),96);self.assertEqual(str(frame.index[-1]),str(self.stamps[95]));self.assertEqual(ev['dataset']['bars'],self.ev['dataset']['bars'][:96])
        result=analyze_frozen_sample(stock,None);self.assertEqual(result['score_card']['input_evidence'],ev)
        self.assertEqual(self.label,self.get_label())
        detail=self.client.get('/api/stocks/s');self.assertEqual(detail.status_code,200);self.assertTrue(detail.json()['reanalysis_available'])
        with get_db() as c:
            history=c.execute("SELECT * FROM stock_market_time_revisions").fetchone()
        self.assertEqual(json.loads(history['before_stock_json'])['chart_path'],'old.png')

    def test_can_move_later_again_using_preserved_original_without_download(self):
        self.assertEqual(self.edit(self.stamps[95]).status_code,200)
        r=self.edit(self.stamps[-1]);self.assertEqual(r.status_code,200,r.text)
        _,ev=frozen_frame(self.stock());self.assertEqual(ev,self.ev);self.assertEqual(self.label,self.get_label())

    def test_missing_target_does_not_destroy_previous_result(self):
        before=self.stock()
        with patch('core.data.fetcher._cache_path',return_value=Path(self.tmp.name)/'missing.csv'),patch('core.data.fetcher.fetch_kline_smart',side_effect=ValueError('行情不可用')):
            r=self.edit('2026-02-01 10:30:00')
        self.assertEqual(r.status_code,400);self.assertEqual(self.stock(),before);self.assertEqual(self.label,self.get_label())

    def test_local_cache_can_extend_current_input_exactly(self):
        data=copy.deepcopy(self.ev['dataset']);data['bars']=data['bars'][:96];data['cutoff']=data['bars'][-1]['time']
        with get_db() as c:c.execute("UPDATE stocks SET end_date=?,kline_end_time=?,score_card_json=? WHERE id='s'",(data['cutoff'],data['cutoff'],json.dumps(dict(input_evidence=dict(dataset=data,sha256=digest(data))))))
        frame=pd.DataFrame(self.ev['dataset']['bars']).set_index('time');frame.index=pd.to_datetime(frame.index)
        from core.data.fetcher import save_to_csv
        path=Path(self.tmp.name)/'cache.csv';save_to_csv(frame,str(path))
        with patch('core.data.fetcher._cache_path',return_value=path),patch('core.data.fetcher.fetch_kline_smart',side_effect=AssertionError('cache must be reused')):
            r=self.edit(self.stamps[-1])
        self.assertEqual(r.status_code,200,r.text);frame,ev=frozen_frame(self.stock());self.assertEqual(str(frame.index[-1]),str(self.stamps[-1]));self.assertEqual(self.label,self.get_label())

    def test_active_task_rejects_edit_and_no_date_only_or_invalid_time(self):
        for value in ['bad','2026-03-01']:
            self.assertIn(self.edit(value).status_code,[400,422])
        with get_db() as c:c.execute("INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,state,created_at) VALUES('task','batch','s','TEST','running','now')")
        before=self.stock();self.assertEqual(self.edit(self.stamps[95]).status_code,400);self.assertEqual(before,self.stock())

    def test_intrabar_time_uses_previous_bar_without_future_data(self):
        target=self.stamps[95]+pd.Timedelta(minutes=15)
        r=self.edit(target);self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(r.json()['adjusted']);self.assertEqual(r.json()['requested_cutoff'],str(target))
        f,ev=frozen_frame(self.stock());self.assertEqual(f.index[-1],self.stamps[95]);self.assertEqual(len(f),96)
        self.assertEqual(self.label,self.get_label())

    def test_sunday_uses_friday_close_without_network(self):
        stamps=[pd.Timestamp(str(day.date())+' '+hour) for day in pd.bdate_range('2026-08-10',periods=20)
                for hour in ['10:30:00','11:30:00','12:30:00','13:30:00','14:30:00','15:30:00','16:00:00']]
        data=copy.deepcopy(self.ev['dataset']);data['bars']=[dict(self.ev['dataset']['bars'][0],id=i,time=str(t)) for i,t in enumerate(stamps)];data['cutoff']=str(stamps[-1])
        with get_db() as c:c.execute("UPDATE stocks SET end_date=?,kline_end_time=?,score_card_json=? WHERE id='s'",(data['cutoff'],data['cutoff'],json.dumps(dict(input_evidence=dict(dataset=data,sha256=digest(data))))))
        with patch('core.data.fetcher.fetch_kline_smart',side_effect=AssertionError('weekend must reuse saved data')):
            r=self.edit('2026-08-30 16:00:00')
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['cutoff'],'2026-08-28 16:00:00');self.assertTrue(r.json()['adjusted'])
        f,_=frozen_frame(self.stock());self.assertEqual(str(f.index[-1]),'2026-08-28 16:00:00');self.assertTrue((f.index<=pd.Timestamp('2026-08-30 16:00:00')).all())
        self.assertEqual(self.label,self.get_label())

    def test_market_holiday_uses_previous_session_without_download(self):
        data=copy.deepcopy(self.ev['dataset']);stamps=pd.date_range('2026-09-01 10:30',periods=79,freq='h')
        data['bars']=[dict(self.ev['dataset']['bars'][0],id=i,time=str(t)) for i,t in enumerate(stamps)];data['bars'].append(dict(data['bars'][-1],id=len(stamps),time='2026-09-04 16:00:00'));data['cutoff']='2026-09-04 16:00:00'
        with get_db() as c:c.execute("UPDATE stocks SET end_date=?,kline_end_time=?,score_card_json=? WHERE id='s'",(data['cutoff'],data['cutoff'],json.dumps(dict(input_evidence=dict(dataset=data,sha256=digest(data))))))
        with patch('core.data.fetcher.fetch_kline_smart',side_effect=AssertionError('holiday must reuse previous session')):
            r=self.edit('2026-09-07 16:00:00')
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['cutoff'],'2026-09-04 16:00:00');self.assertTrue(r.json()['adjusted'])
        self.assertEqual(self.label,self.get_label())

    def test_unavailable_refresh_keeps_nearest_known_prior_bar(self):
        with patch('core.data.fetcher._cache_path',return_value=Path(self.tmp.name)/'missing.csv'),patch('core.data.fetcher.fetch_kline_smart',side_effect=ValueError('offline')):
            r=self.edit('2026-04-01 10:30:00')
        self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['adjusted']);self.assertEqual(r.json()['cutoff'],str(self.stamps[-1]));self.assertEqual(self.label,self.get_label())

    def test_detail_has_clickable_time_editor(self):
        html=self.client.get('/stocks/s?from_page=stocks').text
        for text in ['id="edit-market-time"','id="market-time-dialog"','type="datetime-local"','保存并重新分析','行情时间（交易所当地时间）']:
            self.assertIn(text,html)


if __name__=='__main__':unittest.main()
