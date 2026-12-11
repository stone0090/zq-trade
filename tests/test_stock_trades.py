"""Synthetic protocol fixtures only; these tests do not qualify real market data."""
import gzip,tempfile,unittest
from unittest.mock import patch
from core.data.stock_trades import parse_itch_prefix,fetch_nasdaq_prefix,LENGTHS
DAY='2019-12-30';CUT='2019-12-31T00:00:00Z'
def field(m,a,b,n):m[a:b]=n.to_bytes(b-a,'big')
def msg(kind,ns=1,**kw):
 m=bytearray(LENGTHS[kind]);m[0]=ord(kind);field(m,1,3,1);field(m,5,11,ns)
 if kind=='R':m[11:19]=b'AAPL    ';m[19]=ord('Q');field(m,21,25,100);m[29]=ord('P')
 if kind in ('A','F'):
  field(m,11,19,kw.get('order',1));m[19]=ord('B');field(m,20,24,kw.get('qty',100));m[24:32]=b'AAPL    ';field(m,32,36,kw.get('price',1000000))
 if kind in ('E','C','X','D'):
  field(m,11,19,kw.get('order',1))
  if kind!='D':field(m,19,23,kw.get('qty',10))
  if kind in ('E','C'):field(m,23,31,kw.get('match',1))
  if kind=='C':m[31]=ord(kw.get('printable','Y'));field(m,32,36,kw.get('price',1001000))
 if kind=='U':
  field(m,11,19,kw.get('order',1));field(m,19,27,kw.get('new',2));field(m,27,31,kw.get('qty',90));field(m,31,35,kw.get('price',2000000))
 if kind=='P':
  field(m,20,24,kw.get('qty',10));m[24:32]=b'AAPL    ';field(m,32,36,kw.get('price',1000000));field(m,36,44,kw.get('match',1))
 if kind=='Q':
  field(m,11,19,kw.get('qty',10));m[19:27]=b'AAPL    ';field(m,27,31,kw.get('price',1000000));field(m,31,39,kw.get('match',1));m[39]=ord('O')
 if kind=='B':field(m,11,19,kw.get('match',1))
 return len(m).to_bytes(2,'big')+m
def parse(*records,cutoff=CUT):return parse_itch_prefix(gzip.compress(msg('R',0)+b''.join(records)),DAY,'AAPL',cutoff)
class ParserTests(unittest.TestCase):
 def test_execution_and_replace_price(self):
  r=parse(msg('A'),msg('E',2),msg('U',3),msg('E',4,order=2,match=2))
  self.assertEqual([x['price'] for x in r['rows']],['100','200']);self.assertFalse(r['qualification']['real_POC_eligible'])
 def test_duplicate_execution_does_not_consume_twice(self):
  r=parse(msg('A',qty=20),msg('E',2),msg('E',2),msg('E',3,match=2))
  self.assertEqual(len(r['rows']),2);self.assertEqual(r['audit']['unknown_order_references'],[])
 def test_duplicate_full_fill_is_recognized(self):
  r=parse(msg('A',qty=10),msg('E',2),msg('E',2))
  self.assertEqual(len(r['rows']),1);self.assertEqual(r['audit']['unknown_order_references'],[])
  self.assertEqual(len(r['audit']['duplicate_match_records']),1)
 def test_duplicate_nonprintable_does_not_consume_twice(self):
  r=parse(msg('A',qty=20),msg('C',2,printable='N'),msg('C',2,printable='N'),msg('E',3,match=2))
  self.assertEqual(len(r['rows']),1);self.assertEqual(r['audit']['nonprintable_executions_excluded'],1)
 def test_correction_at_exact_nanosecond_cutoff(self):
  r=parse(msg('P',1),msg('B',2),cutoff=DAY+'T05:00:00.000000002Z')
  self.assertEqual(r['rows'],[]);self.assertEqual(len(r['audit']['broken_trades_removed_by_cutoff']),1)
 def test_trade_at_cutoff_and_one_nanosecond_after(self):
  r=parse(msg('P',2),msg('P',3,match=2),cutoff=DAY+'T05:00:00.000000002Z')
  self.assertEqual(len(r['rows']),1);self.assertEqual(r['rows'][0]['time_since_midnight_ns'],2)
 def test_cancel_does_not_remove_previous_execution(self):
  r=parse(msg('A',qty=20),msg('E',2),msg('X',3),msg('E',4,match=2))
  self.assertEqual(len(r['rows']),1);self.assertEqual(len(r['audit']['unknown_order_references']),1)
 def test_full_gzip_with_partial_frame_rejected(self):
  with self.assertRaises(ValueError):parse_itch_prefix(gzip.compress(msg('R')+msg('P')[:-1]),DAY,'AAPL',CUT)
 def test_printable_and_cross(self):
  r=parse(msg('A'),msg('C',2,printable='N'),msg('C',3,match=2),msg('Q',4,match=3))
  self.assertEqual(len(r['rows']),2);self.assertEqual(r['audit']['nonprintable_executions_excluded'],1)
 def test_correction(self):self.assertEqual(parse(msg('P',1),msg('B',2))['rows'],[])
 def test_duplicate(self):self.assertEqual(len(parse(msg('P'),msg('P'))['rows']),1)
 def test_duplicate_conflict(self):
  with self.assertRaises(ValueError):parse(msg('P'),msg('P',qty=11))
 def test_zero_excluded(self):
  r=parse(msg('P',qty=0));self.assertEqual(r['rows'],[]);self.assertEqual(len(r['audit']['zero_quantity_or_price_records']),1)
 def test_cutoff_and_late_correction(self):
  r=parse(msg('P',1),msg('B',3),msg('P',4,match=2),cutoff=DAY+'T05:00:00.000000002Z')
  self.assertEqual(len(r['rows']),1);self.assertEqual(r['audit']['after_cutoff_trades_excluded'],1)
 def test_disorder(self):
  with self.assertRaises(ValueError):parse(msg('P',2),msg('P',1,match=2))
 def test_unknown_order_is_audited(self):self.assertEqual(len(parse(msg('E'))['audit']['unknown_order_references']),1)
 def test_over_execution(self):
  with self.assertRaises(ValueError):parse(msg('A',qty=1),msg('E',qty=2))
 def test_replace_collision(self):
  with self.assertRaises(ValueError):parse(msg('A'),msg('A',2,order=2),msg('U',3))
 def test_bad_gzip_and_length(self):
  with self.assertRaises(ValueError):parse_itch_prefix(b'bad',DAY,'AAPL',CUT)
  with self.assertRaises(ValueError):parse_itch_prefix(gzip.compress(b'\x00\x01x'),DAY,'AAPL',CUT)
 def test_decompression_limit(self):
  with patch('core.data.stock_trades.MAX_DECOMPRESSED',10):
   with self.assertRaises(ValueError):parse(msg('P'))
class DownloadTests(unittest.TestCase):
 def response(self,raw,range_value):
  from unittest.mock import MagicMock
  r=MagicMock();r.__enter__.return_value=r;r.status_code=206;r.headers={'Content-Range':range_value,'Content-Length':str(len(raw))};r.iter_content.return_value=[raw];return r
 def test_short_response_rejected(self):
  raw=gzip.compress(msg('R'))
  with tempfile.TemporaryDirectory() as d,patch('requests.get',return_value=self.response(raw,'bytes 0-1023/5000')):
   with self.assertRaises(ValueError):fetch_nasdaq_prefix(d+'/capture',DAY,'AAPL',CUT,1024)
 def test_offset_response_rejected(self):
  with tempfile.TemporaryDirectory() as d,patch('requests.get',return_value=self.response(b'x','bytes 1-1024/5000')):
   with self.assertRaises(ValueError):fetch_nasdaq_prefix(d+'/capture',DAY,'AAPL',CUT,1024)
 def test_valid_small_archive_stays_unqualified(self):
  raw=gzip.compress(msg('R')+msg('P'))
  with tempfile.TemporaryDirectory() as d,patch('requests.get',return_value=self.response(raw,f'bytes 0-{len(raw)-1}/{len(raw)}')):
   r=fetch_nasdaq_prefix(d+'/capture',DAY,'AAPL',CUT,1024)
   self.assertEqual(len(r['rows']),1);self.assertFalse(r['qualification']['real_POC_eligible']);self.assertTrue(r['receipt']['requested_range_received'])
if __name__=='__main__':unittest.main()
