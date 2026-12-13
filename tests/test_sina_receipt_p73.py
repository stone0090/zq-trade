"""Replay the actual immutable P72 Sina snapshot; all writes isolated, HTTP mocked."""
import unittest,tempfile,json,hashlib,copy,sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from web.services import source_receipts as receipts
from web.services.research_quotes import fetch_research_bars
from web.services.scan_evidence import freeze_scan
from web.services.scan_joint_m29.contract import sha
FIXTURE=Path(__file__).parent/'fixtures/p73-sina'
ORIGIN=json.loads((FIXTURE/'origin.json').read_text())
class Clock(datetime):
 @classmethod
 def now(cls,*a,**k):return datetime.fromisoformat(ORIGIN['snapshot_observed_at'])
class SinaReceiptTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  response=requests.Response();response.status_code=200;response._content=(FIXTURE/'response.body').read_bytes();response.headers.update(ORIGIN['headers']);response.encoding='gbk'
  self.assertEqual(hashlib.sha256(response.content).hexdigest(),ORIGIN['response_sha256'])
  self.request=patch('requests.get',return_value=response);self.mock=self.request.start();self.clock=patch('core.data.source_receipts.datetime',Clock);self.clock.start()
 def tearDown(self):self.request.stop();self.clock.stop();self.tmp.cleanup()
 def prepare(self):
  frame,meta=fetch_research_bars('000009','cn',datetime.fromisoformat(ORIGIN['evaluation_cutoff']),receipt_dir=self.root/'sources')
  bars=[{'time':str(t),**{k:float(row[k]) for k in ('Open','High','Low','Close','Volume')},'bar_close':t.tz_localize('Asia/Shanghai').isoformat()} for t,row in frame.tail(300).iterrows()]
  data={'schema_version':1,'symbol':'000009','market':'cn','timezone':'Asia/Shanghai','bar_time_convention':'completed_bar_end_exchange_local','bars':bars}
  result={'mode':'standard','direction':'long','market':'cn','last_data_time':meta['closed_bar_end'],'score_card':{'input_evidence':{'dataset':data,'sha256':sha(data)},'market_data_provenance':meta}}
  public,_=freeze_scan(result,b'P73 offline image fixture',self.root/'frozen',task_id='offline-replay',stage='daily_pool',branch='ordinary')
  return meta['source_receipt'],public
 def test_actual_original_raw_replay_and_public_binding(self):
  receipt,public=self.prepare();checks,proof=receipts.verify(receipt,public)
  self.assertEqual(checks,{'source':'met','cutoff':'met','closed_bars':'met'},proof)
  self.assertEqual(receipt['provider_observed_through'],None);self.assertEqual(proof['historical_available_at'],'unknown')
  self.assertEqual(public['decision_cutoff'],ORIGIN['evaluation_cutoff']);self.assertEqual(len(public['bars']),300)
  self.mock.assert_called_once();self.assertEqual(self.mock.call_args.args[0],ORIGIN['url'])
 def test_tampered_raw_is_unknown(self):
  receipt,public=self.prepare();(Path(receipt['directory'])/'response.body').write_bytes(b'tampered')
  checks,proof=receipts.verify(receipt,public);self.assertEqual(checks['source'],'unknown');self.assertEqual(proof['issue'],'raw_sha_mismatch')
 def test_wrong_symbol_request_is_unknown(self):
  receipt,public=self.prepare();p=Path(receipt['directory'])/'http.json';http=json.loads(p.read_text());http['requested_url']=http['requested_url'].replace('sz000009','sz000021');p.write_text(json.dumps(http))
  checks,proof=receipts.verify(receipt,public);self.assertEqual(checks['source'],'unknown');self.assertEqual(proof['issue'],'source_symbol_or_interval_mismatch')
 def test_start_label_cannot_claim_end_label(self):
  receipt,public=self.prepare();receipt['provider_time_label']='start';(Path(receipt['directory'])/'receipt.json').write_text(json.dumps(receipt));public['source']=public['source'].split(':receipt:')[0]+':receipt:'+sha(receipt);public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
  checks,proof=receipts.verify(receipt,public);self.assertEqual(checks['closed_bars'],'unknown');self.assertEqual(proof['issue'],'unsupported_time_semantics')
 def test_historical_availability_is_not_invented(self):
  receipt,public=self.prepare();public['bars'][0]['available_at']=public['bars'][0]['source_time'];public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
  checks,proof=receipts.verify(receipt,public);self.assertEqual(checks['source'],'unknown');self.assertEqual(proof['issue'],'historical_availability_not_proven')
 def test_response_received_after_cutoff_is_unknown(self):
  receipt,public=self.prepare();p=Path(receipt['directory'])/'http.json';http=json.loads(p.read_text());http['response_observed_at']='2026-10-07T00:00:00+00:00';p.write_text(json.dumps(http))
  checks,proof=receipts.verify(receipt,public);self.assertEqual(checks['cutoff'],'unknown');self.assertEqual(proof['issue'],'snapshot_available_after_cutoff')
 def test_original_prefetch_cutoff_cannot_qualify_snapshot(self):
  receipt,public=self.prepare();public['decision_cutoff']=ORIGIN['P72_prefetch_cutoff'];public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
  checks,proof=receipts.verify(receipt,public);self.assertEqual(checks['cutoff'],'unknown');self.assertEqual(proof['issue'],'snapshot_available_after_cutoff')
if __name__=='__main__':unittest.main()
