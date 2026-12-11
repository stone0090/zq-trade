"""Real captured Yahoo responses; explicit boundary scenarios are replayed, not live feeds."""
import unittest,json,sys,hashlib,os
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.data.fetcher import _parse_yahoo_chart
from web.services.research_quotes import completed_bars
from web.services.market_clock import validate_analysis_time
ROOT=Path(__file__).parent/'fixtures/hk-yahoo-p05'
def real_frame():
 p=json.loads((ROOT/'hour.json').read_text());f=_parse_yahoo_chart(p,'0700.HK');periods=p['chart']['result'][0]['meta']['tradingPeriods'];f.attrs.update(provider='yahoo',provider_session_ends={pd.Timestamp(x['start'],unit='s',tz='UTC').tz_convert('Asia/Hong_Kong').date().isoformat():pd.Timestamp(x['end'],unit='s',tz='UTC').isoformat() for day in periods for x in day});return f
class HKTests(unittest.TestCase):
 def test_real_hour_buckets_match_minutes_and_lunch_is_retained(self):
  f=real_frame();o=completed_bars(f,'hk','start',datetime(2026,10,5,9,tzinfo=timezone.utc));day=o.loc[o.index.date==pd.Timestamp('2026-10-05').date()];self.assertEqual(len(day),7);self.assertEqual(pd.Timestamp(o.attrs['quote_bar_end']),pd.Timestamp('2026-10-05T08:10:00+00:00'))
  p=json.loads((ROOT/'minute.json').read_text())['chart']['result'][0];m=pd.DataFrame(p['indicators']['quote'][0],index=pd.to_datetime(p['timestamp'],unit='s',utc=True)).dropna(subset=['open','close']);vol=0
  for t,r in day.iterrows():
   t=pd.Timestamp(t).tz_localize('Asia/Hong_Kong').tz_convert('UTC') if t.tzinfo is None else t
   x=m.loc[(m.index>=t)&(m.index<t+pd.Timedelta(hours=1))];agg=[x.open.iloc[0],x.high.max(),x.low.min(),x.close.iloc[-1],x.volume.sum()]
   self.assertEqual(list(r[['Open','High','Low','Close','Volume']]),agg);vol+=agg[-1]
  all_day=m.loc[m.index.tz_convert('Asia/Hong_Kong').date==pd.Timestamp('2026-10-05').date()];self.assertEqual(vol,all_day.volume.sum())
 def test_lunch_bucket_not_complete_before_1330(self):
  f=real_frame();a=completed_bars(f,'hk','start',datetime(2026,10,5,5,29,tzinfo=timezone.utc));b=completed_bars(f,'hk','start',datetime(2026,10,5,5,30,tzinfo=timezone.utc));self.assertEqual(pd.Timestamp(a.attrs['quote_bar_end']),pd.Timestamp('2026-10-05T04:00:00+00:00'));self.assertEqual(pd.Timestamp(b.attrs['quote_bar_end']),pd.Timestamp('2026-10-05T05:30:00+00:00'))
 def test_auction_not_complete_at_1600_or_1609(self):
  for minute in [0,9]:
   o=completed_bars(real_frame(),'hk','start',datetime(2026,10,5,8,minute,tzinfo=timezone.utc));self.assertEqual(pd.Timestamp(o.attrs['quote_bar_end']),pd.Timestamp('2026-10-05T07:30:00+00:00'))
  self.assertEqual(validate_analysis_time('hk','2026-10-05T16:10:00+08:00',datetime(2026,10,5,9,tzinfo=timezone.utc),include_hk_auction=True),'closed')
  with self.assertRaises(ValueError):validate_analysis_time('hk','2026-10-05T16:10:00+08:00',datetime(2026,10,5,8,9,tzinfo=timezone.utc),include_hk_auction=True)
  with self.assertRaises(ValueError):validate_analysis_time('hk','2026-10-05T16:10:00+08:00',datetime(2026,10,5,9,tzinfo=timezone.utc))
 def test_missing_provider_session_boundary_rejected(self):
  f=real_frame();f.attrs['provider_session_ends'].pop('2026-10-05')
  with self.assertRaises(ValueError):completed_bars(f,'hk','start',datetime(2026,10,5,9,tzinfo=timezone.utc))
 def test_provider_boundary_outside_ten_minutes_rejected(self):
  f=real_frame();f.attrs['provider_session_ends']['2026-10-05']='2026-10-05T08:20:00Z'
  with self.assertRaises(ValueError):completed_bars(f,'hk','start',datetime(2026,10,5,9,tzinfo=timezone.utc))
 def test_research_metadata_hash_and_coverage(self):
  from web.services.research_live import ResearchRuleBackend
  f=completed_bars(real_frame(),'hk','start',datetime(2026,10,5,9,tzinfo=timezone.utc));meta={'provider_time_label':'start','includes_closing_auction':True}
  def rule(*args,frame=None,**kw):return {'score_card':{'input_evidence':{'dataset':{'bars':[{'time':str(t)} for t in frame.index]},'sha256':'old'}}}
  with patch('web.services.research_live.require_isolated'),patch('web.services.research_live.fetch_research_bars',return_value=(f,meta)),patch('web.services.analysis._rule_analyze_stock',side_effect=rule):r=ResearchRuleBackend().analyze('00700')
  e=r['score_card']['input_evidence'];d=e['dataset'];self.assertEqual(d['bar_time_convention'],'completed_bar_end_exchange_local');self.assertEqual(d['provider_time_label'],'start');self.assertEqual(d['timezone'],'Asia/Hong_Kong');self.assertTrue(all('coverage' in b for b in d['bars']));self.assertEqual(e['sha256'],hashlib.sha256(json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest())
if __name__=='__main__':unittest.main()
