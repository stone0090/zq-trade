"""Frozen real membership snapshots; isolated DB, no quotes/model/GT assertions."""
import unittest,sys,shutil,json,hashlib,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from unittest.mock import patch
from fastapi.testclient import TestClient
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.app import app
from web.services import index_universe as service
FIXTURE=Path(__file__).parent/'fixtures/p81-official'
class IndexTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();self.root=Path(self.tmp.name)/'sources';shutil.copytree(FIXTURE,self.root)
  self.data=patch.object(config,'DATA_DIR',Path(self.tmp.name)/'data');self.data.start()
  self.network=patch('requests.sessions.Session.request',side_effect=AssertionError('network forbidden'));self.network.start()
  self.client=TestClient(app)
 def tearDown(self):
  self.client.close();self.network.stop();self.data.stop();super().tearDown()
 def rows(self,sql):
  with get_db() as c:return [dict(r) for r in c.execute(sql)]
 def body(self):return {'directory':str(self.root)}
 def import_(self):
  r=self.client.post('/api/scanner/index-universe/import',json=self.body());self.assertEqual(r.status_code,200,r.text);return r.json()
 def edit(self,name,fn):
  p=self.root/name;obj=json.loads(p.read_text());fn(obj);p.write_text(json.dumps(obj,ensure_ascii=False))
  manifest=self.root/'交付文件SHA.json';d=json.loads(manifest.read_text());d[name]=hashlib.sha256(p.read_bytes()).hexdigest();manifest.write_text(json.dumps(d,ensure_ascii=False))
 def test_real_three_source_counts_union_and_no_workers(self):
  r=self.client.post('/api/scanner/index-universe/preview',json=self.body());self.assertEqual(r.status_code,200)
  self.assertEqual(r.json()['securities'],605);self.assertEqual(r.json()['mapping_verified'],0)
  d=self.import_();self.assertEqual(d['added'],605);self.assertFalse(d['scan_started'])
  self.assertEqual(len(self.rows("SELECT * FROM stocks WHERE monitoring_state='enabled'")),605)
  self.assertEqual(len(self.rows('SELECT * FROM universe_index_memberships')),625)
  for t in ['analysis_tasks','scan_daily_targets','scan_focus','visual_jobs','notifications','labels']:self.assertFalse(self.rows('SELECT * FROM '+t))
 def test_daily_minute_budget_survives_repeated_calls_and_queue_full(self):
  from web.services.two_layer_scan import prepare_daily
  from web.services.analysis_tasks import QueueFull
  self.import_()
  class Manager:
   def submit(self,*args,**kwargs):raise QueueFull('bounded worker full')
  with patch('web.services.scanner.get_task_manager',return_value=Manager()):
   first=prepare_daily();second=prepare_daily()
  self.assertEqual(first['total'],605);self.assertEqual(first['skipped'],20)
  self.assertEqual(first['deferred'],585);self.assertEqual(second['deferred'],605)
  self.assertEqual(len(self.rows("SELECT * FROM scan_daily_targets WHERE state='pending'")),605)
  self.assertEqual(self.rows('SELECT * FROM scan_daily_dispatch_budget')[0]['reserved'],20)
 def test_repeat_is_idempotent_and_archive_is_exact(self):
  a=self.import_();b=self.import_();self.assertEqual(a['snapshot_id'],b['snapshot_id']);self.assertFalse(b['created']);self.assertEqual(b['added'],0)
  row=self.rows('SELECT * FROM universe_index_imports')[0];manifest=json.loads(row['manifest_json'])
  for name,digest in manifest['files'].items():self.assertEqual(hashlib.sha256((Path(row['archive'])/name).read_bytes()).hexdigest(),digest)
 def test_shared_HK_member_is_one_instrument_with_two_sources(self):
  self.import_();r=self.client.get('/api/scanner/instruments?search=00700').json();self.assertEqual(r['total'],1)
  self.assertEqual({x['index'] for x in r['items'][0]['index_sources']},{'hsi','hstech'});self.assertEqual(r['items'][0]['symbol'],'00700')
 def test_preserve_manual_disabled_and_historical_GT(self):
  with get_db() as c:
   c.execute("UPDATE stocks SET symbol='00700',monitoring_state='paused',symbol_name='manual-name' WHERE id='s'")
   c.execute("INSERT INTO stocks(id,symbol,market,end_date,status,created_at) VALUES('historical','00700','hk','2026-03-09','completed','2026-10-01')")
   c.execute("INSERT INTO labels(id,stock_id,dl_grade,created_at,updated_at) VALUES('gt','historical','S','2026-10-01','2026-10-01')")
   c.execute("UPDATE stocks SET market='hk' WHERE id='s'")
  before=self.stock();history=self.rows("SELECT * FROM stocks WHERE id='historical'");labels=self.rows('SELECT * FROM labels')
  self.assertEqual(self.import_()['added'],604);self.assertEqual(self.stock(),before);self.assertEqual(self.rows("SELECT * FROM stocks WHERE id='historical'"),history);self.assertEqual(self.rows('SELECT * FROM labels'),labels)
 def test_legacy_HK_alias_reused_without_changing_user_stock(self):
  with get_db() as c:c.execute("UPDATE stocks SET symbol='0001',market='hk',monitoring_state='archived' WHERE id='s'")
  before=self.stock();self.assertEqual(self.import_()['added'],604);self.assertEqual(self.stock(),before)
  member=self.rows("SELECT * FROM universe_index_memberships WHERE symbol='00001'")[0];self.assertEqual(member['stock_id'],'s')
 def test_source_and_normalized_tamper_rejected_before_DB_writes(self):
  (self.root/'hsi-constituents.raw').write_bytes(b'tampered')
  self.assertEqual(self.client.post('/api/scanner/index-universe/import',json=self.body()).status_code,400)
  self.assertFalse(self.rows('SELECT * FROM universe_index_imports'));self.assertEqual(len(self.rows('SELECT * FROM stocks')),1)
 def test_fake_count_and_duplicate_member_rejected_even_with_new_hash(self):
  self.edit('hsi-normalized.json',lambda rows:rows.__setitem__(1,rows[0]))
  self.assertEqual(self.client.post('/api/scanner/index-universe/preview',json=self.body()).status_code,400)
 def test_proxy_or_market_code_corruption_rejected(self):
  self.edit('hsi-normalized.json',lambda rows:rows[0].update(source_kind='ETF_proxy'))
  self.assertEqual(self.client.post('/api/scanner/index-universe/import',json=self.body()).status_code,400)
 def test_snapshot_dates_hashes_and_mapping_unknown_preserved(self):
  self.import_();info=self.client.get('/api/scanner/index-universe').json();self.assertEqual(info['actual_mapping_verified'],0);self.assertFalse(info['sp500_official_complete'])
  self.assertEqual({x['data_time'] for x in info['indexes']},{'2026-10-06 16:08:26','20260930'})
  r=self.client.get('/api/scanner/instruments?search=000009').json()['items'][0];self.assertEqual(r['symbol'],'000009');proof=r['index_sources'][0];self.assertFalse(proof['actual_provider_mapping']['verified']);self.assertFalse(proof['quote_symbol_proposal_verified']);self.assertIsNone(proof['membership_effective_date'])
 def test_index_filter_counts_and_coverage_do_not_claim_scanned(self):
  self.import_()
  item=self.client.get('/api/scanner/instruments').json()['items'][0]
  self.assertEqual(item['scan_schedule_label'],'调度未开启');self.assertIsNone(item['next_focus_check_at'])
  for index,count in [('hsi',95),('hstech',30),('csi500',500)]:self.assertEqual(self.client.get('/api/scanner/instruments',params={'index_code':index}).json()['total'],count)
  info=self.client.get('/api/scanner/index-universe').json();self.assertEqual(info['prepared_today'],0);self.assertTrue(all(x['prepared_today']==0 for x in info['indexes']))
 def test_immutable_source_ledger_and_corrupt_archive_rejected(self):
  self.import_()
  with get_db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM universe_index_memberships')
  archive=Path(self.rows('SELECT * FROM universe_index_imports')[0]['archive']);(archive/'membership/hsi-normalized.json').write_bytes(b'bad')
  self.assertEqual(self.client.post('/api/scanner/index-universe/import',json=self.body()).status_code,400)

 def test_existing_daily_then_import_full_reconciles_606_without_work_or_overwrite(self):
  from web.services.two_layer_scan import daily_start,prepare_daily
  from web.services.analysis_tasks import QueueFull
  with get_db() as c:c.execute("UPDATE stocks SET symbol='AAPL',monitoring_state='enabled' WHERE id='s'")
  day=daily_start()
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='completed',result_id='prior-immutable-result' WHERE stock_id='s'")
  original=self.rows("SELECT * FROM scan_daily_targets WHERE stock_id='s'")[0]
  self.import_();self.assertEqual(len(self.rows('SELECT * FROM scan_daily_targets')),1)
  with patch('web.services.scanner.get_task_manager') as manager:
   manager.return_value.submit.side_effect=QueueFull('test holds all work')
   result=prepare_daily()
  self.assertEqual(result['total'],605);self.assertEqual(result['submitted'],0)
  self.assertEqual(len(self.rows('SELECT * FROM scan_daily_targets')),606)
  self.assertEqual(self.rows('SELECT * FROM scan_daily_batches')[0]['total'],606)
  self.assertEqual(self.rows("SELECT * FROM scan_daily_targets WHERE stock_id='s'")[0],original)
  self.assertFalse(self.rows('SELECT * FROM analysis_tasks'))
 def test_scheduled_daily_reconciles_added_enabled_members_and_keeps_retry(self):
  from web.services.two_layer_scan import daily_start
  with get_db() as c:c.execute("UPDATE stocks SET symbol='AAPL',monitoring_state='enabled' WHERE id='s'")
  day=daily_start()
  with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='failed',retry_at='2090-01-01',error='prior failure',failures=3 WHERE stock_id='s'")
  original=self.rows("SELECT * FROM scan_daily_targets WHERE stock_id='s'")[0]
  self.import_();daily_start(day)
  self.assertEqual(len(self.rows('SELECT * FROM scan_daily_targets')),606)
  self.assertEqual(self.rows("SELECT * FROM scan_daily_targets WHERE stock_id='s'")[0],original)
  self.assertFalse(self.rows('SELECT * FROM analysis_tasks'))

if __name__=='__main__':unittest.main()
