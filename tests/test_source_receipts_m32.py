"""Snapshot verification mechanisms; captured fixture is not a live-source claim."""
import copy,json,tempfile,unittest
from types import SimpleNamespace
from pathlib import Path
from datetime import datetime,timezone,timedelta
from core.data.fetcher import _parse_yahoo_chart,validate_hourly_data
from web.services.research_quotes import completed_bars
from web.services.source_receipts import capture,finish,verify
from web.services.scan_joint_m29.contract import sha,InputError,validate_bars
from web.services.scan_evidence import freeze_scan
import pandas as pd

class ReceiptTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
 def fixture(self):
  raw=Path('tests/fixtures/hk-yahoo-p05/hour.json').read_bytes();p=json.loads(raw);m=p['chart']['result'][0]['meta']
  f=validate_hourly_data(_parse_yahoo_chart(p,'0700.HK'))
  f.attrs.update(provider='yahoo',provider_observed_through=datetime.fromtimestamp(m['regularMarketTime'],timezone.utc).isoformat(),provider_session_ends={pd.Timestamp(v['start'],unit='s',tz='UTC').tz_convert('Asia/Hong_Kong').date().isoformat():datetime.fromtimestamp(v['end'],timezone.utc).isoformat() for day in m['tradingPeriods'] for v in day})
  d=capture(SimpleNamespace(content=raw,status_code=200,headers={}),self.tmp.name,'https://query1.finance.yahoo.com/v8/finance/chart/0700.HK');now=datetime.now(timezone.utc)
  c=completed_bars(f,'hk','start',now)
  receipt=finish(d,f,c,market='hk',symbol='00700',label='start',evaluation_cutoff=now)
  bars=[dict(id=i,time=str(pd.Timestamp(c.attrs['closed_bar_times'][i]).tz_convert('Asia/Hong_Kong').tz_localize(None)),bar_close=c.attrs['closed_bar_times'][i],**{k:float(r[k]) for k in ('Open','High','Low','Close','Volume')}) for i,(_,r) in enumerate(c.iterrows())]
  data={'symbol':'00700','bars':bars,'timezone':'Asia/Hong_Kong','bar_time_convention':'completed_bar_end_exchange_local'}
  result={'mode':'standard','direction':'long','market':'hk','last_data_time':bars[-1]['time'],'score_card':{'input_evidence':{'dataset':data,'sha256':sha(data)},'market_data_provenance':{'source_receipt':receipt}}}
  public,directory=freeze_scan(result,b'engineering-placeholder',self.tmp.name,task_id='fixture',stage='daily_pool',branch='ordinary')
  return receipt,public
 def test_raw_normalization_and_completed_rows_replay(self):
  r,p=self.fixture();checks,proof=verify(r,p);self.assertEqual(set(checks.values()),{'met'});self.assertEqual(proof['verified_rows'],len(p['bars']));self.assertEqual(proof['historical_available_at'],'unknown')
 def test_raw_or_normalized_sha_tampering_is_rejected(self):
  for file in ('response.body','normalized.json'):
   r,p=self.fixture();path=Path(r['directory'])/file
   if file.endswith('.body'):path.write_bytes(path.read_bytes()+b' ')
   else:
    rows=json.loads(path.read_text());rows[0]['Close']+=1;path.write_text(json.dumps(rows))
   checks,proof=verify(r,p);self.assertEqual(checks['source'],'unknown');self.assertIn('sha_mismatch',proof['issue'])
 def test_response_observed_after_evaluation_cutoff_rejected(self):
  r,p=self.fixture();p['decision_cutoff']=(datetime.fromisoformat(r['snapshot_observed_at'])-timedelta(seconds=1)).isoformat()
  p['input_sha256']=sha({k:v for k,v in p.items() if k!='input_sha256'})
  checks,proof=verify(r,p);self.assertEqual(checks['closed_bars'],'unknown');self.assertEqual(proof['issue'],'snapshot_available_after_cutoff')
 def test_unclosed_or_changed_public_rows_rejected(self):
  for mode in ('future','price','availability'):
   r,p=self.fixture()
   if mode=='future':p['bars'][-1]['source_time']=(datetime.fromisoformat(p['decision_cutoff'])+timedelta(hours=1)).isoformat()
   elif mode=='price':p['bars'][0]['close']+=1
   else:p['bars'][0]['available_at']=(datetime.fromisoformat(p['decision_cutoff'])+timedelta(seconds=1)).isoformat()
   p['input_sha256']=sha({k:v for k,v in p.items() if k!='input_sha256'})
   checks,proof=verify(r,p);self.assertEqual(checks['cutoff'],'unknown');self.assertTrue(proof['issue'])
 def test_receipt_swap_and_unqualified_csv_cannot_pass(self):
  r,p=self.fixture();r['response_sha256']='0'*64;self.assertEqual(verify(r,p)[0]['source'],'unknown')
  self.assertEqual(set(verify(None,p)[0].values()),{'unknown'})
 def test_offsets_compare_instants_and_do_not_accept_future(self):
  bar=dict(bar_id='b0',source_time='2026-10-06T15:30:00+08:00',open=1,high=2,low=1,close=2,volume=1)
  validate_bars([bar],'2026-10-06T10:00:00+00:00')
  with self.assertRaises(InputError):validate_bars([bar],'2026-10-06T06:00:00+00:00')
