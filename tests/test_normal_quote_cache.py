"""Qualified reuse must preserve prices and never substitute an older bucket."""
import hashlib,json,sys,unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from web.services.normal_quotes import fetch_bars

class CacheTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp()
  self.now=datetime.fromisoformat('2026-11-02T00:00:00+08:00')
  self.source=Path(self.tmp.name)/'receipt';self.source.mkdir()
  raw=b'isolated synthetic source';(self.source/'response.body').write_bytes(raw)
  self.receipt={'directory':str(self.source),'response_sha256':hashlib.sha256(raw).hexdigest()}
  (self.source/'receipt.json').write_text(json.dumps(self.receipt))
  self.frame=pd.DataFrame({'Open':[1.1234567890123457],'High':[2.0],'Low':[1.0],'Close':[1.2345678901234567],'Volume':[100.]},index=pd.to_datetime(['2026-10-30T15:30:00']))
  self.frame.attrs={'closed_bar_times':['2026-10-30T16:00:00-04:00'],'bar_spans':[]}
  self.meta={'closed_bar_end':'2026-10-30T16:00:00-04:00','source_receipt':self.receipt,'cache_used':False}
 def seed(self):
  with patch('web.services.normal_quotes.fetch_research_bars',return_value=(self.frame,self.meta)) as remote:
   fetch_bars('TEST','us',now=self.now)
  self.assertEqual(remote.call_count,1)
 def test_same_completed_bucket_reuses_exact_prices_and_receipt(self):
  self.seed()
  with patch('web.services.normal_quotes.fetch_research_bars') as remote:
   frame,meta=fetch_bars('TEST','us',now=self.now)
  remote.assert_not_called();pd.testing.assert_frame_equal(frame,self.frame)
  self.assertTrue(meta['cache_used']);self.assertEqual(frame.attrs,self.frame.attrs)
 def test_new_completed_bucket_failure_cannot_fall_back(self):
  self.seed()
  with patch('web.services.normal_quotes.fetch_research_bars',side_effect=ValueError('fresh provider failure')) as remote:
   with self.assertRaisesRegex(ValueError,'fresh provider failure'):
    fetch_bars('TEST','us',now=datetime.fromisoformat('2026-11-02T11:00:00-05:00'))
  self.assertEqual(remote.call_count,1)
 def test_corrupt_source_invalidates_cache(self):
  self.seed();(self.source/'response.body').write_bytes(b'altered')
  with patch('web.services.normal_quotes.fetch_research_bars',side_effect=ValueError('refresh required')):
   with self.assertRaisesRegex(ValueError,'refresh required'):fetch_bars('TEST','us',now=self.now)
 def test_open_before_first_completed_hour_can_analyze_previous_close(self):
  from web.services.normal_quotes import analysis_mode
  self.assertEqual(analysis_mode('us','2026-10-30T16:00:00-04:00',datetime.fromisoformat('2026-11-02T10:00:00-05:00')),'closed')
 def test_previous_close_becomes_stale_once_new_hour_has_completed(self):
  from web.services.normal_quotes import analysis_mode
  with self.assertRaises(ValueError):
   analysis_mode('us','2026-10-30T16:00:00-04:00',datetime.fromisoformat('2026-11-02T11:00:00-05:00'))
