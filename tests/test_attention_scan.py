"""Ordinary tiers, rule dispatch and alerts; temporary database, no network."""
import sys,unittest,json
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
import test_scanner as fixtures
from web import config
from web.database import get_db
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.two_layer_scan import prepare_attention

class AttentionTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();config.CHARTS_DIR.mkdir()
  self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=lambda *a:fixtures.ScannerTests.result(self))
  with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
  self.manager.start=lambda:None
  self.patches=[patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.market_clock.validate_analysis_time',return_value='live')]
  for p in self.patches:p.start()
 def tearDown(self):
  self.manager.shutdown()
  for p in reversed(self.patches):p.stop()
  super().tearDown()
 def rows(self,table):
  with get_db() as c:return [dict(r) for r in c.execute('SELECT * FROM '+table)]
 def run_one(self):
  prepare_attention(['s']);task=self.rows('analysis_tasks')[-1]
  self.manager.run_task(task['id']);return self.rows('analysis_tasks')[-1]
 def test_qualified_normal_result_reaches_outbox_without_visual_queue(self):
  self.assertEqual(self.run_one()['state'],'completed')
  self.assertEqual(len(self.rows('notification_outbox')),1)
  self.assertEqual(self.rows('scan_daily_targets')[0]['state'],'completed')
  self.assertFalse(self.rows('visual_jobs'));self.assertFalse(self.rows('scan_focus'));self.assertFalse(self.rows('labels'))
  from web.routes.scanner import focus_list
  self.assertEqual(len(focus_list()['current_daily_assessments']),1)
  from web.services.qualification_reader import for_result
  with self.assertRaisesRegex(ValueError,'普通规则'):
   for_result(self.rows('scan_results')[0]['id'])
 def test_observed_unknown_direction_completes_but_cannot_alert(self):
  def unresolved(*a):
   r=fixtures.ScannerTests.result(self);r['direction']='unknown'
   r['score_card'].update(analysis_direction='unknown',direction_resolution={'version':'observed-DN-direction-v1','status':'not_observed'})
   return r
  self.manager.analyze=unresolved
  self.assertEqual(self.run_one()['state'],'completed')
  self.assertEqual(len(self.rows('scan_results')),1);self.assertFalse(self.rows('notification_outbox'))
 def test_soon_attention_cannot_bypass_unobserved_direction_or_send_alert(self):
  def prelaunch(*a):
   r=fixtures.ScannerTests.result(self);r['direction']='unknown'
   r['grades'].update(sf_grade='待定',dn_grade='待定')
   r['score_card'].update(analysis_direction='unknown',direction_resolution={'version':'observed-DN-direction-v1','status':'not_observed'})
   return r
  self.manager.analyze=prelaunch
  review={'version':'directional-attention-v1','horizon':'soon','reason':'尚未启动的条件关注','notification_eligible':False,'branches':{}}
  with patch('web.services.opportunity_horizon.attention_review',return_value=review):
   self.assertEqual(self.run_one()['state'],'completed')
  self.assertEqual(self.stock()['opportunity_horizon'],'soon')
  self.assertFalse(self.rows('opportunities'));self.assertFalse(self.rows('notification_outbox'))
 def test_normal_worker_calls_rules_not_model_preparation(self):
  self.manager.analyze=None
  with patch('web.services.normal_scan.analyze',return_value=fixtures.ScannerTests.result(self)) as rules,patch('web.services.vision_backend.analyze_two_layer') as visual:
   self.assertEqual(self.run_one()['state'],'completed')
  self.assertEqual(rules.call_args.kwargs['context']['direction'],'auto');visual.assert_not_called()
 def test_closed_market_can_submit_due_analysis(self):
  from web.services.scanner import submit_scan
  with patch('web.services.scanner.market_open',return_value=False):
   self.assertEqual(submit_scan(automatic=True,layer='attention',day='2026-11-02')['submitted'],1)
  self.assertEqual(len(self.rows('analysis_tasks')),1)
  self.assertEqual(sum(r['reserved'] for r in self.rows('scan_daily_dispatch_budget')),1)
 def test_non_soon_does_not_dispatch_outside_after_close_window(self):
  from datetime import datetime
  from web.services.scanner import submit_scan
  with get_db() as c:
   c.execute("UPDATE stocks SET opportunity_horizon='week',next_scan_at='2026-11-02T15:10:00',scan_window_start_at='2026-11-02T15:10:00',scan_deadline_at='2026-11-03T09:00:00' WHERE id='s'")
  for stamp in ('2026-11-02T15:09:59','2026-11-03T09:00:00'):
   with patch('web.services.scanner.datetime') as clock:
    clock.now.return_value=datetime.fromisoformat(stamp)
    self.assertEqual(submit_scan(automatic=True,layer='attention',day='2026-11-02')['submitted'],0)
  self.assertFalse(self.rows('analysis_tasks'))
 def test_non_soon_can_dispatch_after_close_before_deadline(self):
  from datetime import datetime
  from web.services.scanner import submit_scan
  with get_db() as c:
   c.execute("UPDATE stocks SET opportunity_horizon='week',next_scan_at='2026-11-02T15:10:00',scan_window_start_at='2026-11-02T15:10:00',scan_deadline_at='2026-11-03T09:00:00' WHERE id='s'")
  with patch('web.services.scanner.datetime') as clock:
   clock.now.return_value=datetime.fromisoformat('2026-11-02T15:10:00')
   self.assertEqual(submit_scan(automatic=True,layer='attention',day='2026-11-02')['submitted'],1)
 def test_sweep_marks_suspended_ledger_instead_of_infinite_pending(self):
  from web.services.two_layer_scan import _sweep
  with get_db() as c:c.execute("UPDATE stocks SET opportunity_horizon='soon',next_scan_at=NULL WHERE id='s'")
  with patch('web.services.security_status.blocked',return_value=True):
   self.assertEqual(_sweep()['daily']['submitted'],0)
  self.assertEqual(self.rows('scan_daily_targets')[0]['state'],'suspended')
  self.assertFalse(self.rows('analysis_tasks'))
 def test_sweep_batch_total_tracks_later_due_members(self):
  from web.services.two_layer_scan import _sweep
  with get_db() as c:c.execute("UPDATE stocks SET opportunity_horizon='soon',next_scan_at=NULL WHERE id='s'")
  _sweep()
  with get_db() as c:c.execute("INSERT INTO stocks(id,symbol,market,status,created_at,monitoring_state,opportunity_horizon) VALUES('later','LATER','us','pending','2026-11-01','enabled','soon')")
  _sweep()
  self.assertEqual(self.rows('scan_daily_batches')[0]['total'],2)
 def test_failure_preserves_backoff_and_day_attempt_count(self):
  self.manager.analyze=lambda *a:(_ for _ in ()).throw(ValueError('provider unavailable'))
  self.assertEqual(self.run_one()['state'],'failed')
  self.assertEqual(self.stock()['scan_failures'],1);self.assertTrue(self.stock()['next_scan_at'])
  self.assertEqual(self.rows('scan_daily_targets')[0]['failures'],1)
 def test_backend_does_not_force_long_context_on_short_rule_result(self):
  from web.services.normal_scan import analyze
  from web.services.scan_context import NORMAL_SUPPORT
  r=fixtures.ScannerTests.result(self);r['direction']='short'
  with patch('web.services.normal_scan.NormalRuleBackend.analyze',return_value=r) as backend:
   out=analyze('TEST',None,str(config.CHARTS_DIR),context=NORMAL_SUPPORT)
  self.assertEqual(out['direction'],'short');self.assertNotIn('task_context',backend.call_args.kwargs)
 def test_feishu_fields_are_readable_and_keep_both_clocks(self):
  from web.services.alert_delivery import alert_fields
  r=fixtures.ScannerTests.result(self);r['last_price']=344.7900085449219
  fields=alert_fields({'id':'test','symbol':'TEST','direction':'short','data_time':'2026-10-30 16:00:00','result_created_at':'2026-11-02T00:49:56.539167'},r,'http://localhost:8000')
  self.assertEqual(fields['参考价格'],'344.79');self.assertEqual(fields['方向'],'做空')
  self.assertEqual(fields['分析时间'],'2026-11-02 00:49:56');self.assertEqual(fields['行情时间'],'2026-10-30 16:00:00')
  self.assertIn('DN:',fields['六维评级'])
  self.assertNotIn('识别理由',fields)
 def test_feishu_detail_url_is_a_real_clickable_markdown_link(self):
  from web.services.notifier import FeishuWebhookNotifier
  notifier=FeishuWebhookNotifier('https://example.invalid/not-used')
  with patch.object(notifier,'_post',return_value=(True,'')) as post,patch.object(notifier,'_log'):
   self.assertTrue(notifier.send_card('测试',{'详情链接':'http://localhost:8000/opportunities/test'}))
  self.assertIn('[查看图表与评级](http://localhost:8000/opportunities/test)',post.call_args.args[0]['card']['elements'][0]['text']['content'])
