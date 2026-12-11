"""Critical workflow regressions; all writes use a temporary database."""
import sys, tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from web import config
from web.database import init_db,get_db
from web.services import trader,analysis,monitor
from core.data.fetcher import _standardize_columns,validate_hourly_data

class WorkflowFixture:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
        config.DB_PATH=Path(self.tmp.name)/'test.db'; config.CHARTS_DIR=Path(self.tmp.name)/'charts'; config.LABELED_CASES_CSV=Path(self.tmp.name)/'labels.csv';init_db()
        with get_db() as c:
            c.execute("INSERT INTO stocks(id,symbol,market,status,watch_status,last_price,kline_end_time,created_at) VALUES ('s','TEST','us','completed','idle',100,'2026-03-09 15:30:00','2026-10-03')")
    def tearDown(self):
        from web.services.analysis_tasks import shutdown_task_manager
        shutdown_task_manager()
        config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV=self.old;self.tmp.cleanup()
    def stock(self):
        with get_db() as c:return dict(c.execute("SELECT * FROM stocks WHERE id='s'").fetchone())
    def setting(self,key,val):
        with get_db() as c:c.execute("INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES (?,?,'2026-10-03')",(key,str(val)))

class WorkflowTests(WorkflowFixture, unittest.TestCase):
    def test_chinese_date_and_corrupt_cache(self):
        df=pd.DataFrame({'日期':['2026-03-09 10:30'],'开盘':[1],'最高':[2],'最低':[1],'收盘':[2],'成交量':[100]})
        self.assertEqual(_standardize_columns(df).index[0].year,2026)
        bad=pd.DataFrame({'Open':[1],'High':[2],'Low':[1],'Close':[2],'Volume':[1]},index=pd.to_datetime([0]))
        with self.assertRaises(ValueError):validate_hourly_data(bad)
    def test_order_risk_duplicate_and_close(self):
        self.setting('risk_pct',2);r=trader.execute_paper_trade(self.stock(),stop_loss=95,take_profit=120)
        self.assertEqual(r['quantity'],400);self.assertEqual(self.stock()['watch_status'],'holding')
        with self.assertRaises(ValueError):trader.execute_paper_trade(self.stock())
        self.assertTrue(trader.close_order(r['order_id'],110)['ok']); self.assertEqual(self.stock()['watch_status'],'idle')
        self.assertFalse(trader.close_order(r['order_id'],110)['ok'])
        self.assertEqual(trader.get_account_summary()['account']['current_capital'],104000)
    def test_atr_and_equity_drawdown(self):
        self.setting('stop_loss_type','atr');self.setting('atr_multiplier',2)
        with self.assertRaises(ValueError):trader.execute_paper_trade(self.stock())
        with get_db() as c:c.execute("UPDATE stocks SET score_card_json=? WHERE id='s'",(json.dumps({'risk_metadata':{'atr':2}}),))
        r=trader.execute_paper_trade(self.stock());self.assertEqual(r['stop_loss'],96)
        with get_db() as c:c.execute("UPDATE stocks SET last_price=120 WHERE id='s'")
        self.assertEqual(trader.get_account_summary()['equity'],105000)
        with get_db() as c:c.execute("UPDATE stocks SET last_price=100 WHERE id='s'")
        self.assertAlmostEqual(trader.get_account_summary()['account']['max_drawdown'],4.76)
    def test_snapshot_date_and_chart_copy(self):
        from web.routes.labels import upsert_label
        from web.models import LabelUpsert
        chart=Path(self.tmp.name)/'latest.png';chart.write_bytes(b'old chart')
        with get_db() as c:c.execute("UPDATE stocks SET chart_path=?,updated_at='2026-10-03' WHERE id='s'",(str(chart),))
        out=upsert_label('s',LabelUpsert(dl_grade='S'),from_page='universe');chart.write_bytes(b'new chart')
        with get_db() as c:r=dict(c.execute('SELECT * FROM stocks WHERE id=?',(out['new_stock_id'],)).fetchone())
        self.assertEqual(r['end_date'],'2026-03-09 15:30:00');self.assertEqual(Path(r['chart_path']).read_bytes(),b'old chart')
    def test_exact_intraday_cutoff_excludes_future_bars(self):
        from core.data import fetcher
        index=pd.date_range('2026-03-06 09:30:00',periods=100,freq='h')
        frame=pd.DataFrame({'Open':10,'High':11,'Low':9,'Close':10,'Volume':100},index=index)
        cache=Path(self.tmp.name)/'hourly.csv';fetcher.save_to_csv(frame,str(cache))
        for symbol in ['AAPL','00700','600211']:
            with patch.object(fetcher,'_cache_path',return_value=cache):
                data=fetcher.fetch_kline_smart(symbol,end_date='2026-03-09 11:30:00',bars=30)
            self.assertEqual(str(data.index[-1]),'2026-03-09 11:30:00')
            self.assertTrue((data.index<=pd.Timestamp('2026-03-09 11:30:00')).all())

    def test_cancel_in_flight_does_not_commit(self):
        def fake(*args):
            analysis.stop_analysis('s');return {}
        with patch.object(analysis,'analyze_stock',side_effect=fake):analysis.analyze_stocks_sync(['s'],str(config.DB_PATH),str(config.CHARTS_DIR))
        self.assertEqual(self.stock()['status'],'error')
    def test_failed_refresh_blocks_decisions(self):
        with patch.object(analysis,'analyze_stock',side_effect=ValueError('offline')):self.assertEqual(monitor.refresh_stock_data([self.stock()]),0)
        self.assertEqual(self.stock()['status'],'error');monitor.run_daily_scan();self.assertEqual(self.stock()['watch_status'],'idle')
    def test_schedule_persist_pause_and_restart(self):
        from scheduler import engine
        engine.start_scheduler()
        try:
            engine.pause_job('scan_sweep');engine.update_job_trigger('scan_sweep','interval',{'minutes':7})
            self.assertIsNone(engine.get_scheduler().get_job('scan_sweep').next_run_time)
            engine.stop_scheduler();engine.start_scheduler()
            job=engine.get_scheduler().get_job('scan_sweep');self.assertEqual(job.trigger.interval.total_seconds(),420);self.assertIsNone(job.next_run_time)
        finally:engine.stop_scheduler()

class FeatureTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        from web.app import app
        self.client=TestClient(app)
    def test_pages_and_read_apis(self):
        for url in ('/','/dashboard','/universe','/trading','/scheduler','/settings',
                    '/api/universe/stats','/api/universe/stocks','/api/monitor/stats',
                    '/api/monitor/stocks','/api/dashboard/summary','/api/trading/summary',
                    '/api/trading/positions','/api/trading/history','/api/settings',
                    '/api/scheduler/jobs','/api/stocks/progress'):
            with self.subTest(url=url):self.assertEqual(self.client.get(url).status_code,200)
    def test_label_import_filter_export_delete(self):
        c=self.client
        r=c.post('/api/stocks/import',json={'symbols':['AAPL','AVGO'],'end_date':'2026-03-09','tags':['test']})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['imported'],2);sid=r.json()['stock_ids'][0]
        self.assertEqual(c.post('/api/stocks/import',json={'symbols':['AAPL'],'end_date':'2026-03-09'}).json()['skipped'],1)
        self.assertEqual(c.put(f'/api/stocks/{sid}/label',json={'dl_grade':'S','reason':'check'}).status_code,200)
        self.assertEqual(c.get(f'/api/stocks/{sid}/label').json()['reason'],'check')
        self.assertEqual(c.get('/api/stocks',params={'label_status':'labeled'}).json()['total'],1)
        self.assertIn('AAPL',c.get('/api/export').text)
        self.assertEqual(c.delete(f'/api/stocks/{sid}').status_code,200)
        self.assertNotIn('AAPL',config.LABELED_CASES_CSV.read_text())
    def test_invalid_input_and_missing_ids(self):
        c=self.client
        for path,body in (('/api/stocks/import',{'symbols':['AAPL'],'end_date':'bad'}),
                          ('/api/stocks/batch-update',{'stock_ids':['s'],'tag_mode':'wrong'})):
            self.assertEqual(c.post(path,json=body).status_code,422)
        self.assertEqual(c.put('/api/stocks/s/label',json={'dl_grade':'invalid'}).status_code,422)
        self.assertEqual(c.get('/api/stocks/missing').status_code,404)
        self.assertEqual(c.get('/api/stocks/s/chart').status_code,404)
        self.assertEqual(c.put('/api/settings',json={'items':[{'key':'risk_pct','value':'nan'}]}).status_code,400)
        self.assertEqual(c.put('/api/scheduler/jobs/scan_sweep/trigger',json={'trigger':'interval','trigger_args':{'minutes':0}}).status_code,400)
    def test_manual_buy_close_and_reset(self):
        c=self.client
        r=c.post('/api/monitor/s/buy');self.assertEqual(r.status_code,200);oid=r.json()['order_id']
        self.assertEqual(c.post('/api/monitor/s/buy').status_code,400)
        self.assertEqual(c.post('/api/trading/close',json={'order_id':oid,'close_price':-1}).status_code,400)
        self.assertEqual(c.post('/api/trading/close',json={'order_id':oid,'close_price':110}).status_code,200)
        self.assertEqual(c.post('/api/trading/reset').status_code,200)
        self.assertEqual(c.get('/api/trading/summary').json()['account']['total_trades'],0)
    def test_universe_lifecycle(self):
        c=self.client
        with patch('web.routes.universe._trigger_background_analysis'):
            r=c.post('/api/universe/add',json={'symbol':'NEW'});self.assertTrue(r.json()['ok']);sid=r.json()['stock_id']
            self.assertEqual(c.post(f'/api/universe/{sid}/confirm').status_code,200)
            self.assertTrue(c.post(f'/api/universe/{sid}/remove').json()['ok'])
            self.assertTrue(c.post('/api/universe/add',json={'symbol':'NEW'}).json()['ok'])
        with get_db() as db:self.assertEqual(db.execute('SELECT watch_status FROM stocks WHERE id=?',(sid,)).fetchone()[0],'pending')
    def test_tags_and_batch_sync(self):
        c=self.client
        sid=c.post('/api/stocks/import',json={'symbols':['AAPL'],'end_date':'2026-03-09','tags':['old']}).json()['stock_ids'][0]
        c.put(f'/api/stocks/{sid}/label',json={'dl_grade':'S'})
        tag=c.get('/api/tags').json()[0]
        self.assertEqual(c.put('/api/tags/'+tag['id'],json={'name':'renamed'}).status_code,200)
        self.assertIn('renamed',config.LABELED_CASES_CSV.read_text())
        self.assertEqual(c.post('/api/stocks/batch-update',json={'stock_ids':[sid],'end_date':'2026-03-10','tags':['other']}).status_code,200)
        self.assertIn('2026-03-10',config.LABELED_CASES_CSV.read_text())
    def test_changed_date_invalidates_chart_and_conflict_rejected(self):
        c=self.client
        with get_db() as db:db.execute("UPDATE stocks SET end_date='2026-03-09',chart_path='old.png' WHERE id='s'")
        self.assertEqual(c.put('/api/stocks/s',json={'end_date':'2026-03-10'}).status_code,200)
        self.assertIsNone(self.stock()['chart_path']);self.assertEqual(self.stock()['status'],'pending')
        c.post('/api/stocks/import',json={'symbols':['TEST'],'end_date':'2026-03-11'})
        self.assertEqual(c.put('/api/stocks/s',json={'end_date':'2026-03-11'}).status_code,409)
    def test_stale_cache_refresh_blocks_trading(self):
        with patch.object(analysis,'analyze_stock',return_value={'refresh_failed':True}):
            self.assertEqual(monitor.refresh_stock_data([self.stock()]),0)
        self.assertEqual(self.stock()['status'],'error')

    def test_fundamental_yield_units(self):
        from web.services.fundamentals import fetch_fundamentals
        with patch('yfinance.Ticker') as ticker,patch('web.services.fundamentals.time.sleep'):
            ticker.return_value.info={'dividendYield':5.56,'dividendRate':2,'currentPrice':40,'currency':'CNY'}
            self.assertEqual(fetch_fundamentals('600211','cn')['dividend_yield'],0.05)

    def test_cash_cap_and_half_risk(self):
        self.setting('risk_pct',90)
        r=trader.execute_paper_trade(self.stock(),stop_loss=99)
        self.assertEqual(r['quantity'],1000)
        trader.close_order(r['order_id'],100)
        self.setting('risk_pct',2)
        with get_db() as c:c.execute("UPDATE stocks SET position_size='0.5R做' WHERE id='s'")
        r=trader.execute_paper_trade(self.stock(),stop_loss=95)
        self.assertEqual(r['quantity'],200)

    def test_concurrent_order_limit(self):
        from concurrent.futures import ThreadPoolExecutor
        def attempt(_):
            try:return trader.execute_paper_trade(self.stock())['ok']
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sum(pool.map(attempt,range(2))),1)
    def test_focus_job_checks_holding_stop(self):
        from scheduler import jobs
        r=trader.execute_paper_trade(self.stock())
        with get_db() as c:c.execute("UPDATE stocks SET last_price=90 WHERE id='s'")
        with patch.object(jobs,'_is_market_hours',return_value=True),patch.object(monitor,'refresh_stock_data',return_value=1):
            jobs.focus_monitor()
        self.assertEqual(self.stock()['watch_status'],'idle')
        self.assertEqual(trader.get_trade_history()[0]['close_reason'],'stop_loss')

if __name__=='__main__':unittest.main()
