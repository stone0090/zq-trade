import unittest,sys
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web.services.premarket_schedule import next_window,following_plan,capacity,refresh

class WindowTests(unittest.TestCase):
 def test_friday_close_to_monday_open_with_dst(self):
  p=next_window('us','2026-10-30T15:00:00-04:00')
  self.assertEqual(p['start'].isoformat(),'2026-10-30T20:10:00+00:00')
  self.assertEqual(p['deadline'].isoformat(),'2026-11-02T14:00:00+00:00')
 def test_after_close_success_is_not_scanned_again_same_window(self):
  p=following_plan('us','week','2026-10-30T17:00:00-04:00')
  self.assertEqual(p['start'].isoformat(),'2026-11-02T21:10:00+00:00')
 def test_us_half_day_and_holiday(self):
  p=next_window('us','2026-11-27T11:00:00-05:00')
  self.assertEqual(p['start'].isoformat(),'2026-11-27T18:10:00+00:00')
  self.assertEqual(p['session'],'2026-11-30')
 def test_late_work_rolls_to_next_after_close_window(self):
  p=next_window('cn','2026-11-02T09:05:00+08:00')
  self.assertEqual(p['start'].isoformat(),'2026-11-02T07:10:00+00:00')
  self.assertEqual(p['session'],'2026-11-03')

class CapacityTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp()
  with get_db() as c:
   c.execute("UPDATE stocks SET market='cn',monitoring_state='enabled',opportunity_horizon='other' WHERE id='s'")
   c.executemany("INSERT INTO stocks(id,symbol,market,monitoring_state,status,created_at) VALUES(?,?,'cn','enabled','pending','2026-11-01')",[(str(i),'X'+str(i)) for i in range(999)])
 def test_thousand_stocks_cannot_be_assumed_done_in_five_minutes(self):
  with get_db() as c:
   refresh(c,datetime.fromisoformat('2026-11-02T08:55:00+08:00'))
   p=capacity(c,datetime.fromisoformat('2026-11-02T08:55:00+08:00'))
  cn=next(x for x in p['plans'] if x['market']=='cn')
  self.assertEqual(cn['pending'],1000);self.assertTrue(cn['at_risk'])
 def test_after_close_has_time_for_the_same_thousand(self):
  with get_db() as c:
   refresh(c,datetime.fromisoformat('2026-11-02T15:11:00+08:00'))
   p=capacity(c,datetime.fromisoformat('2026-11-02T15:11:00+08:00'))
  cn=next(x for x in p['plans'] if x['market']=='cn')
  self.assertEqual(cn['pending'],1000);self.assertFalse(cn['at_risk'])

class PreparedOnlyTests(WorkflowFixture,unittest.TestCase):
 def test_legacy_visual_pending_is_not_a_finished_normal_scan(self):
  import json
  card={'joint_judgement':{'decision':'UNKNOWN','issues':[{'code':'visual_review_pending'}]}}
  with get_db() as c:
   c.execute("UPDATE stocks SET market='cn',monitoring_state='enabled',last_scan_success_at='2026-10-29T09:00:00',opportunity_horizon='other',next_scan_at='2026-11-15T15:10:00',scan_deadline_at='2026-11-16T09:00:00',score_card_json=? WHERE id='s'",(json.dumps(card),))
   refresh(c,datetime.fromisoformat('2026-11-02T20:00:00+08:00'))
  self.assertTrue(self.stock()['next_scan_at'].startswith('2026-11-02T15:10:00'))
  self.assertTrue(self.stock()['scan_deadline_at'].startswith('2026-11-03T09:00:00'))
  self.assertEqual(self.stock()['last_scan_success_at'],'2026-10-29T09:00:00')
 def test_completed_normal_result_keeps_its_future_cadence(self):
  import json
  card={'scan_execution_policy':'attention-v4','joint_judgement':{'decision':'UNKNOWN','issues':[{'code':'visual_review_pending'}]}}
  with get_db() as c:
   c.execute("UPDATE stocks SET monitoring_state='enabled',opportunity_horizon='other',next_scan_at='2026-11-15T15:10:00',scan_deadline_at='2026-11-16T09:00:00',score_card_json=? WHERE id='s'",(json.dumps(card),))
   refresh(c,datetime.fromisoformat('2026-11-02T20:00:00+08:00'))
  self.assertEqual(self.stock()['next_scan_at'],'2026-11-15T15:10:00')
