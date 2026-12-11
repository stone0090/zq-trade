"""Scheduler submission -> actual worker/freeze, captured source, no outbound IO."""
import json
from pathlib import Path
from unittest.mock import patch
from tests.test_shadow_entry_p50 import EntryTests
from web.database import get_db
from web import config
from web.services.scan_context import load


class ScheduledFreezeTests(EntryTests):
 def test_scheduler_ordinary_rules_do_not_wait_for_disabled_model(self):
  from scheduler.jobs import scan_sweep
  with patch('web.services.scanner.get_task_manager',return_value=self.manager),patch('web.services.scanner.market_open',return_value=True),patch('web.services.opportunity_horizon.scan_window_open',return_value=True):
   scan_sweep()
   with get_db() as c:first=c.execute('SELECT id FROM analysis_tasks').fetchone()[0]
   self.manager.run_task(first)
   scan_sweep()
  with get_db() as c:
   tasks=[dict(r) for r in c.execute('SELECT * FROM analysis_tasks')]
   self.assertEqual(len(tasks),1);self.assertEqual(tasks[0]['state'],'completed',tasks[0])
   context=load(c,first);self.assertEqual(context['direction'],'auto')
   result=json.loads(c.execute('SELECT result_json FROM scan_results WHERE task_id=?',(first,)).fetchone()[0])
   self.assertNotIn('joint_judgement',result['score_card'])
   self.assertEqual(c.execute('SELECT COUNT(*) FROM visual_jobs').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)
   self.assertFalse(list(config.CHARTS_DIR.rglob('request.json')))

 def test_scheduler_failure_does_not_publish_rule_only_result(self):
  from web.services.two_layer_scan import daily_start,daily_pending
  from web.services.scanner import submit_scan
  day=daily_start()
  with patch('web.services.scanner.get_task_manager',return_value=self.manager):
   submit_scan(daily_pending(day),layer='daily',day=day,source='scheduled')
  with get_db() as c:tid=c.execute('SELECT id FROM analysis_tasks').fetchone()[0]
  with patch('web.services.vision_backend.render_clean_png',side_effect=OSError('freeze rendering unavailable')):
   self.manager.run_task(tid)
  with get_db() as c:
   self.assertEqual(c.execute('SELECT state FROM analysis_tasks WHERE id=?',(tid,)).fetchone()[0],'failed')
   self.assertEqual(c.execute('SELECT COUNT(*) FROM scan_results').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)
