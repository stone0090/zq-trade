import unittest
from datetime import datetime
from web.services.opportunity_horizon import classify,next_due
class HorizonTests(unittest.TestCase):
 def test_stages(self):
  g=dict(dl_grade='S',pt_grade='A',lk_grade='A',sf_grade='1st',ty_grade='A',dn_grade='待定')
  self.assertEqual(classify(g)[0],'soon')
  self.assertEqual(classify({**g,'ty_grade':'B'})[0],'week')
  self.assertEqual(classify({**g,'sf_grade':'2nd'})[0],'week')
  self.assertEqual(classify({**g,'lk_grade':'B'})[0],'fortnight')
  for change in ({'dl_grade':'C'},{'lk_grade':'待定'},{'sf_grade':'3rd'}):self.assertEqual(classify({**g,**change})[0],'other')
 def test_weekend_and_intervals(self):
  start='2026-10-09T03:00:00'
  from web.services.market_clock import market_open
  from datetime import timezone
  for horizon,minimum in [('soon',1/24),('week',1),('fortnight',7),('other',14)]:
   due=datetime.fromisoformat(next_due('us',horizon,start))
   self.assertGreater(due,datetime.fromisoformat(start))
   if horizon!='soon':self.assertGreaterEqual((due-datetime.fromisoformat(start)).total_seconds(),(minimum-1)*86400)
   if horizon=='soon':self.assertEqual((due-datetime.fromisoformat(start)).total_seconds(),3600)

 def local_due(self,market,horizon,stamp):
  from zoneinfo import ZoneInfo
  from web.services.opportunity_horizon import ZONES
  return datetime.fromisoformat(next_due(market,horizon,stamp)).astimezone(ZoneInfo(ZONES[market])).isoformat()
 def test_us_next_trading_day_crosses_dst_without_utc_day_skip(self):
  self.assertEqual(self.local_due('us','week','2026-10-30T15:45:00-04:00'),'2026-10-30T16:10:00-04:00')
 def test_cn_lunch_analysis_is_due(self):
  self.assertEqual(self.local_due('cn','soon','2026-11-02T11:00:00+08:00'),'2026-11-02T12:00:00+08:00')
 def test_weekend_hourly_analysis_is_due_while_closed(self):
  self.assertEqual(self.local_due('us','soon','2026-10-31T18:20:00-04:00'),'2026-10-31T19:20:00-04:00')
 def test_daily_skips_holiday_but_hourly_can_run_after_halfday_close(self):
  self.assertEqual(self.local_due('us','week','2026-11-25T15:00:00-05:00'),'2026-11-25T16:10:00-05:00')
  self.assertEqual(self.local_due('us','soon','2026-11-27T12:45:00-05:00'),'2026-11-27T13:45:00-05:00')
 def test_weekly_and_fortnight_use_exchange_dates(self):
  self.assertEqual(self.local_due('us','fortnight','2026-11-02T15:55:00-05:00'),'2026-11-09T16:10:00-05:00')
  self.assertEqual(self.local_due('us','other','2026-11-02T15:55:00-05:00'),'2026-11-16T16:10:00-05:00')
