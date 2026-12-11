"""Original M64 source fingerprint tests; isolated DB/archive, no external effects."""
import unittest,sys,json,shutil,hashlib
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from test_release_evidence import result
from web import config
from web.database import get_db
from web.app import app
from fastapi.testclient import TestClient
from web.services import proxy_universe as service,index_universe
from web.services.two_layer_scan import daily_start,record
ROOT=Path('/Users/stone/Documents/Work/交易体系研究/协调/M64美股IVV临时代理库')
OFFICIAL=Path(__file__).parent/'fixtures/p81-official'
class ProxyTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();self.data=patch.object(config,'DATA_DIR',Path(self.tmp.name)/'data');self.data.start()
  self.network=patch('requests.sessions.Session.request',side_effect=AssertionError('network forbidden'));self.network.start();self.client=TestClient(app)
  with get_db() as c:c.execute("UPDATE stocks SET symbol='AAPL',monitoring_state='enabled',source_type='manual' WHERE id='s'")
 def tearDown(self):
  self.client.close();self.network.stop();self.data.stop();super().tearDown()
 def import_(self):return service.import_snapshot(str(ROOT))
 def rows(self,sql):
  with get_db() as c:return [dict(r) for r in c.execute(sql)]
 def test_original_504_members_four_receipts_classes_and_no_jobs(self):
  p=service.preview(str(ROOT));self.assertEqual(p['members'],504);self.assertEqual(p['mapping_verified'],4);self.assertFalse(p['sp500_official_complete'])
  r=self.import_();self.assertEqual(r['added'],503);self.assertEqual(r['reused'],1);self.assertFalse(r['scan_started'])
  rows=self.rows('select * from universe_proxy_memberships');self.assertEqual(len(rows),504);self.assertEqual(len({x['stock_id'] for x in rows}),504)
  sources={x['source_ticker']:json.loads(x['evidence_json']) for x in rows};self.assertNotIn('HOLX',sources);self.assertEqual(sources['BRK B']['code'],'BRK-B');self.assertEqual(sources['BF B']['code'],'BF-B');self.assertIn('GOOG',sources);self.assertIn('GOOGL',sources)
  self.assertEqual(sum(x['actual_provider_mapping']['verified'] for x in sources.values()),4)
  for table in ['analysis_tasks','scan_results','notification_outbox','scan_focus']:self.assertFalse(self.rows('select * from '+table))
 def test_repeat_keeps_AAPL_exact_and_immutable_archive(self):
  before=self.stock();self.import_();first=self.rows('select * from universe_proxy_memberships');self.assertFalse(self.import_()['created']);self.assertEqual(self.stock(),before);self.assertEqual(first,self.rows('select * from universe_proxy_memberships'))
  with get_db() as c:
   row=c.execute('select manifest_json from universe_proxy_imports').fetchone();m=json.loads(row[0]);self.assertTrue(all(hashlib.sha256((Path(m['archive'])/n).read_bytes()).hexdigest()==h for n,h in m['files'].items()))
 def test_official_sources_and_today_completed_members_are_preserved(self):
  index_universe.import_snapshot(str(OFFICIAL));day=daily_start();
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='completed',result_id='synthetic-before' WHERE stock_id='s'")
  official=self.rows('select * from universe_index_memberships');self.import_()
  self.assertEqual(self.rows('select * from universe_index_memberships'),official);self.assertEqual(len(official),625)
  self.assertEqual(len(self.rows('select * from scan_daily_targets')),1109);self.assertEqual(self.rows("select state,result_id from scan_daily_targets where stock_id='s'")[0],{'state':'completed','result_id':'synthetic-before'})
 def test_revoke_preserves_shared_history_and_GT_and_pauses_only_own(self):
  with get_db() as c:
   c.execute("INSERT INTO labels(id,stock_id,dl_grade,created_at,updated_at) VALUES('synthetic-GT','s','S','2026-09-01','2026-09-01')")
   c.execute("INSERT INTO stocks(id,symbol,market,status,end_date,created_at) VALUES('history','AAPL','us','completed','2026-09-01','2026-09-01')")
  self.import_();labels=self.rows('select * from labels');stock=self.stock();history=self.rows("select * from stocks where id='history'")
  response=self.client.post('/api/scanner/proxy-universe/revoke');self.assertEqual(response.status_code,200,response.text);out=response.json();self.assertEqual(out['paused_exclusive'],503);self.assertFalse(service.revoke()['revoked']);self.assertEqual(stock,self.stock());self.assertEqual(labels,self.rows('select * from labels'));self.assertEqual(history,self.rows("select * from stocks where id='history'"));self.assertEqual(len(self.rows('select * from universe_proxy_memberships')),504)
 def test_manual_adoption_survives_withdrawal(self):
  self.import_();r=self.client.post('/api/scanner/instruments',json={'symbols':['NVDA']});self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(service.revoke()['paused_exclusive'],502);self.assertEqual(self.rows("select monitoring_state from stocks where symbol='NVDA'")[0]['monitoring_state'],'enabled')
 def test_reactivation_does_not_undo_manual_changes(self):
  self.import_();service.revoke();sid=self.rows("select id from stocks where symbol='NVDA'")[0]['id'];r=self.client.put('/api/scanner/instruments/tags',json={'stock_ids':[sid],'tags':['manual'],'symbols':[]});self.assertEqual(r.status_code,200,r.text)
  self.import_();self.assertEqual(self.rows("select monitoring_state from stocks where symbol='NVDA'")[0]['monitoring_state'],'paused');self.assertEqual(self.rows("select monitoring_state from stocks where symbol='MSFT'")[0]['monitoring_state'],'enabled')
 def test_symbol_alias_reuses_same_class_not_company(self):
  with get_db() as c:
   c.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,created_at) VALUES('brkb','BRK.B','us','paused','2026-09-01')")
   c.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,created_at) VALUES('brka','BRK-A','us','enabled','2026-09-01')")
  self.import_();self.assertEqual(self.rows("select stock_id from universe_proxy_memberships where source_ticker='BRK B'")[0]['stock_id'],'brkb');self.assertFalse(self.rows("select * from universe_proxy_memberships where stock_id='brka'"))
 def test_proxy_filter_and_source_kind_never_claim_official(self):
  self.import_();r=self.client.get('/api/scanner/instruments',params={'index_code':service.ID,'search':'AAPL'});self.assertEqual(r.status_code,200,r.text);proof=r.json()['items'][0]['index_sources'][0];self.assertEqual(proof['source_kind'],service.KIND);self.assertFalse(proof['official_index_membership_verified'])
  self.assertEqual(self.client.get('/api/scanner/instruments',params={'index_code':service.ID}).json()['total'],504);service.revoke();self.assertEqual(self.client.get('/api/scanner/instruments',params={'index_code':service.ID}).json()['total'],0)
 def test_tamper_rejected_without_DB_write(self):
  root=Path(self.tmp.name)/'tamper';shutil.copytree(ROOT,root);p=root/'临时代理导入候选.json';p.write_bytes(p.read_bytes()+b' ')
  with self.assertRaises(ValueError):service.import_snapshot(str(root))
  self.assertFalse(self.rows('select * from universe_proxy_imports'))
 def test_revoke_cancelled_targets_tasks_and_direct_result_cannot_restore_focus(self):
  self.import_();day=daily_start();sid=self.rows("select id from stocks where symbol='MSFT'")[0]['id'];sid2=self.rows("select id from stocks where symbol='NVDA'")[0]['id']
  from web.services.opportunities import record_result
  from test_scanner import ScannerTests
  config.CHARTS_DIR.mkdir(parents=True,exist_ok=True)
  with get_db() as c:
   c.execute("INSERT INTO scan_runs(id,source,started_at,total) VALUES('p84','manual','2026-10-07',1)");c.execute('INSERT INTO scan_run_layers VALUES(?,?,?)',('p84','daily',day))
   c.execute("INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,state,created_at,purpose,scan_run_id) VALUES('queued','p84',?,'MSFT','queued','2026-10-07','scan','p84')",(sid,))
   c.execute("INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,state,created_at,purpose,scan_run_id) VALUES('running','p84',?,'NVDA','running','2026-10-07','scan','p84')",(sid2,))
   c.execute("UPDATE scan_daily_targets SET state='queued' WHERE stock_id=?",(sid,));c.execute("INSERT INTO scan_focus VALUES(?,'synthetic','2026-10-07','2000-01-01','2099-01-01','2000-01-01','synthetic')",(sid,))
  with patch('web.services.market_clock.validate_analysis_time',return_value='live'):
   with get_db() as c:
    c.execute("INSERT INTO scan_runs(id,source,started_at,total) VALUES('old-focus','manual','2026-10-07',1)");c.execute("INSERT INTO scan_run_layers VALUES('old-focus','focus',NULL)")
    record_result(c,{'id':'synthetic-old-focus','stock_id':sid,'scan_run_id':'old-focus'},ScannerTests.result(self),config.CHARTS_DIR)
  self.assertEqual(self.rows('select state from notification_outbox')[0]['state'],'pending')
  frozen=self.rows('select * from scan_results')
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='queued' WHERE stock_id=?",(sid,))
  service.revoke()
  self.assertTrue(all(r['state']=='cancelled' for r in self.rows('select * from analysis_tasks')))
  with get_db() as c:
   raw=result('1st');raw['score_card'].pop('release_phase_evidence');record(c,{'id':'queued','stock_id':sid,'scan_run_id':'p84'},'synthetic-result',raw,'2026-10-07T05:00:00')
  self.assertFalse(self.rows('select * from scan_focus'));self.assertEqual(self.rows("select state from scan_daily_targets where stock_id='"+sid+"'")[0]['state'],'cancelled');self.assertEqual(self.rows('select state from notification_outbox')[0]['state'],'cancelled');self.assertEqual(self.rows('select * from scan_results'),frozen)
  from web.services.alert_delivery import deliver_due
  sink=Mock()
  with get_db() as c:self.assertIsNone(record_result(c,{'id':'queued','stock_id':sid,'scan_run_id':'p84'},raw,config.CHARTS_DIR))
  with patch('web.services.alert_delivery.get_notifier',return_value=sink):self.assertEqual(deliver_due(),0)
  sink.send_card.assert_not_called()
if __name__=='__main__':unittest.main()
