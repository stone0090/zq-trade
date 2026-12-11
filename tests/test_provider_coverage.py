import unittest,json
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
from web.services.research_quotes import completed_bars
class ProviderCoverageTests(unittest.TestCase):
 def frame(self):
  f=pd.DataFrame({'Open':[1,1],'High':[2,2],'Low':[1,1],'Close':[2,2],'Volume':[10,10]},index=pd.to_datetime(['2026-10-06 09:30','2026-10-06 10:30']))
  f.attrs.update(provider='yahoo',provider_session_ends={'2026-10-06':'2026-10-06T08:10:00+00:00'},provider_observed_through='2026-10-06T03:19:00+00:00');return f
 def test_wall_clock_closed_but_delayed_provider_not_complete(self):
  f=self.frame();r=completed_bars(f,'hk','start',datetime(2026,10,6,3,34,tzinfo=timezone.utc));self.assertEqual(len(r),1);self.assertEqual(r.attrs['quote_bar_end'],'2026-10-06T10:30:00+08:00')
 def test_provider_catches_up_then_bucket_is_complete(self):
  f=self.frame();f.attrs['provider_observed_through']='2026-10-06T03:30:01+00:00';r=completed_bars(f,'hk','start',datetime(2026,10,6,3,46,tzinfo=timezone.utc));self.assertEqual(len(r),2);self.assertEqual(r.attrs['quote_bar_end'],'2026-10-06T11:30:00+08:00')
 def test_wall_clock_remains_independent_limit(self):
  f=self.frame();f.attrs['provider_observed_through']='2026-10-06T04:00:00+00:00';r=completed_bars(f,'hk','start',datetime(2026,10,6,3,20,tzinfo=timezone.utc));self.assertEqual(len(r),1)
 def test_closed_session_analysis_remains_usable(self):
  f=self.frame();r=completed_bars(f,'hk','start',datetime(2026,10,6,12,0,tzinfo=timezone.utc));self.assertEqual(len(r),1)

 def test_fetch_requires_usable_provider_observation_time(self):
  from unittest.mock import patch,Mock
  from web.services.research_quotes import fetch_research_bars
  payload=json.loads(Path('tests/fixtures/hk-yahoo-p05/hour.json').read_text())
  for value in (None,True,-1):
   payload['chart']['result'][0]['meta']['regularMarketTime']=value
   response=Mock();response.json.return_value=payload
   with patch('requests.get',return_value=response):
    with self.assertRaisesRegex(ValueError,'最新成交时间'):fetch_research_bars('00700','hk',datetime(2026,10,6,3,34,tzinfo=timezone.utc))
