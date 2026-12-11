"""Auditable public stock trade capture. Partial archives never qualify a POC.

No credentials or mutable business data. Nasdaq ITCH lengths/offsets follow the
publisher's 5.0 specification; raw bytes and original nanosecond fields survive.
"""
import csv,hashlib,io,json,re,time,zlib
from collections import Counter
from datetime import datetime,date,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

ADAPTER_VERSION='nasdaq-itch-prefix-v1'
SPEC_URL='https://nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHSpecification.pdf'
MAX_COMPRESSED=8*1024*1024
MAX_DECOMPRESSED=64*1024*1024
LENGTHS={'S':12,'R':39,'H':25,'Y':20,'L':26,'V':35,'W':12,'K':28,'J':35,'h':21,'A':36,'F':40,'E':31,'C':36,'X':23,'D':19,'U':35,'P':44,'Q':40,'B':19,'I':50,'N':20}

def sha(raw):return hashlib.sha256(raw).hexdigest()
def instant(value):
 t=datetime.fromisoformat(value.replace('Z','+00:00'))
 if not t.tzinfo:raise ValueError('截点必须含时区')
 return t.astimezone(timezone.utc)
def epoch_ns(value):
 # datetime truncates sub-microsecond digits; compare original nanoseconds.
 match=re.search(r'\.(\d+)(?=Z$|[+-]\d\d:\d\d$)',value)
 digits=match.group(1) if match else ''
 if len(digits)>9:raise ValueError('时间精度超过纳秒')
 t=instant(value).replace(microsecond=0)
 delta=t-datetime(1970,1,1,tzinfo=timezone.utc)
 return (delta.days*86400+delta.seconds)*10**9+int(digits.ljust(9,'0') or '0')
def ns_time(day,ns):
 if not 0<=ns<86400*10**9:raise ValueError('ITCH日内纳秒越界')
 # Keep nanosecond precision in the serialized label. The timezone convention
 # is declared, not silently elevated to independently verified provenance.
 base=datetime.combine(day,datetime.min.time(),ZoneInfo('America/New_York'))+timedelta(seconds=ns//10**9)
 return base.strftime('%Y-%m-%dT%H:%M:%S')+f'.{ns%10**9:09d}'+base.strftime('%z')[:3]+':'+base.strftime('%z')[3:]

def parse_itch_prefix(raw,day,symbol,cutoff):
 if len(raw)>MAX_COMPRESSED:raise ValueError('压缩内容超过适配上限')
 day=date.fromisoformat(day);end=instant(cutoff);end_ns=epoch_ns(cutoff)
 if not re.fullmatch(r'[A-Z0-9.\-]{1,8}',symbol):raise ValueError('股票代码无效')
 if not raw.startswith(b'\x1f\x8b'):raise ValueError('来源不是gzip ITCH归档')
 z=zlib.decompressobj(31)
 try:data=z.decompress(raw,MAX_DECOMPRESSED+1)
 except zlib.error as e:raise ValueError('gzip数据损坏') from e
 if len(data)>MAX_DECOMPRESSED or z.unconsumed_tail:raise ValueError('解压内容超过适配上限')
 if z.unused_data:raise ValueError('不支持附加或多段gzip成员')
 stocks={};orders={};trades={};seen={};executions={};counts=Counter();events=[];errors=[];offset=0;number=0;prior=None;out_of_order=0;zero=[];duplicates=[];nonprintable=0;broken=[];past=0;system=[]
 def integer(m,a,b):return int.from_bytes(m[a:b],'big')
 def add_trade(m,ns,quantity,price,match,kind):
  nonlocal past
  if quantity==0 or price==0:
   zero.append({'message_number':number,'quantity':quantity,'price_integer':price});return
  key=str(match);value={'id':f'{day.isoformat()}:{match}','time':ns_time(day,ns),'time_since_midnight_ns':ns,'price':str(Decimal(price)/10000),'quantity':quantity,'source_match_number':match,'source_message_type':kind,'source_message_number':number,'uncompressed_offset':offset}
  fingerprint=(ns,quantity,price)
  if key in seen:
   if seen[key]!=fingerprint:raise ValueError('相同成交match号内容冲突；不猜测或自动覆盖')
   duplicates.append({'match_number':match,'message_number':number});return
  seen[key]=fingerprint
  if epoch_ns(value['time'])>end_ns:past+=1;return
  if trades and ns<next(reversed(trades.values()))['time_since_midnight_ns']:raise ValueError('目标成交时间乱序，不静默排序')
  trades[key]=value
 while offset+2<=len(data):
  length=int.from_bytes(data[offset:offset+2],'big');start=offset+2
  if length<11:raise ValueError('ITCH消息长度不足')
  if start+length>len(data):break
  m=data[start:start+length];kind=chr(m[0]);number+=1;counts[kind]+=1
  if kind not in LENGTHS or LENGTHS[kind]!=length:raise ValueError('未知类型或ITCH消息长度不匹配：'+kind)
  loc=integer(m,1,3);ns=integer(m,5,11)
  if ns>=86400*10**9:raise ValueError('消息时间越界')
  if prior is not None and ns<prior:out_of_order+=1
  prior=ns
  if kind=='R':
   stock=m[11:19].decode('ascii').strip()
   if loc in stocks and stocks[loc]['symbol']!=stock:raise ValueError('股票locate映射冲突')
   stocks[loc]={'symbol':stock,'market_category':chr(m[19]),'round_lot_size':integer(m,21,25),'authenticity':chr(m[29])}
  if kind=='S':system.append({'event':chr(m[11]),'time_since_midnight_ns':ns})
  target=stocks.get(loc,{}).get('symbol')==symbol
  if target and kind in ('A','F'):
   order=integer(m,11,19)
   if m[24:32].decode('ascii').strip()!=symbol:raise ValueError('订单股票与目录不一致')
   if order in orders:raise ValueError('活动订单引用重复')
   orders[order]={'quantity':integer(m,20,24),'price':integer(m,32,36)}
  elif target and kind=='U':
   old=orders.pop(integer(m,11,19),None)
   if old is None:errors.append({'kind':'unknown_replace_order','message_number':number})
   else:
    new=integer(m,19,27)
    if new in orders:raise ValueError('替换订单引用与活动订单冲突')
    orders[new]={'quantity':integer(m,27,31),'price':integer(m,31,35)}
  elif target and kind in ('E','C','X','D'):
   if kind in ('E','C'):
    execution_match=integer(m,23,31)
    # Preserve the original execution payload to deduplicate even when the
    # first occurrence exhausted and removed its order from the live book.
    if execution_match in executions:
     if executions[execution_match]!=m:raise ValueError('重复执行消息内容冲突')
     duplicates.append({'match_number':execution_match,'message_number':number})
     offset=start+length
     continue
    executions[execution_match]=m
   order=integer(m,11,19);old=orders.get(order)
   if old is None:errors.append({'kind':'unknown_order_reference','message_number':number,'type':kind})
   elif kind=='D':del orders[order]
   else:
    quantity=integer(m,19,23)
    repeated=str(integer(m,23,31)) if kind in ('E','C') else None
    if repeated in seen:
     price=old['price'] if kind=='E' else integer(m,32,36)
     if seen[repeated]!=(ns,quantity,price):raise ValueError('相同成交match号内容冲突')
     duplicates.append({'match_number':int(repeated),'message_number':number})
     offset=start+length
     continue
    if quantity>old['quantity']:raise ValueError('执行/撤销量超过已知订单剩余量')
    old['quantity']-=quantity
    if kind in ('E','C'):
     match=integer(m,23,31);price=old['price'] if kind=='E' else integer(m,32,36)
     if kind=='C' and m[31:32]==b'N':nonprintable+=1
     elif kind=='C' and m[31:32]!=b'Y':raise ValueError('Printable标志无效')
     else:add_trade(m,ns,quantity,price,match,kind)
    if old['quantity']==0:del orders[order]
  elif target and kind=='P':
   if m[24:32].decode('ascii').strip()!=symbol:raise ValueError('成交股票与目录不一致')
   add_trade(m,ns,integer(m,20,24),integer(m,32,36),integer(m,36,44),kind)
  elif target and kind=='Q':
   if m[19:27].decode('ascii').strip()!=symbol:raise ValueError('交叉成交股票与目录不一致')
   add_trade(m,ns,integer(m,11,19),integer(m,27,31),integer(m,31,39),kind)
  elif kind=='B':
   match=str(integer(m,11,19))
   if match in trades and epoch_ns(ns_time(day,ns))<=end_ns:
    broken.append({'match_number':int(match),'message_number':number});trades.pop(match)
  offset=start+length
 if z.eof and offset!=len(data):raise ValueError('完整gzip内存在不完整ITCH消息')
 rows=list(trades.values())
 # Authentic publisher endpoint and decodable executions are useful evidence,
 # but prefix/venue/timezone/corrections completeness cannot prove full POC.
 return {'schema_version':1,'adapter_version':ADAPTER_VERSION,'symbol':symbol,'market':'us','venue':'Nasdaq execution system only','price_currency':'USD','quantity_unit':'shares','price_adjustment':'unadjusted_native_execution_price','source_day':day.isoformat(),'timezone_convention':'America/New_York','timezone_qualification':'declared_market_convention_not_explicit_in_read_totalview_spec','cutoff':cutoff,'raw_sha256':sha(raw),'rows':rows,'audit':{'messages':number,'types':dict(counts),'parsed_uncompressed_bytes':offset,'trailing_partial_message_bytes':len(data)-offset,'gzip_stream_eof':z.eof,'message_timestamp_out_of_order_count':out_of_order,'unknown_order_references':errors,'duplicate_match_records':duplicates,'zero_quantity_or_price_records':zero,'nonprintable_executions_excluded':nonprintable,'broken_trades_removed_by_cutoff':broken,'after_cutoff_trades_excluded':past,'system_events':system,'symbol_directory':[v for v in stocks.values() if v['symbol']==symbol],'last_complete_message_time_since_midnight_ns':prior},'qualification':{'raw_execution_fields':'observed' if rows else 'no_target_trades','frozen_range_coverage':'partial_prefix_only','all_market_coverage':False,'full_archive_integrity_verified':False,'subsequent_corrections_covered':False,'real_POC_eligible':False,'source_qualification':'unknown','missing':['完整选定范围及后续更正覆盖','完整归档校验和或合格传输连续性','TotalView时间基准的专门来源核验','单场所与目标结构覆盖适用性','与冻结图表日期及复权口径兼容']},'field_mapping':{'R':'locate=bytes1:3; symbol=11:19; production_flag=29','A/F':'order_ref=11:19; quantity=20:24 shares; native_price=32:36 /10000','U':'old_ref=11:19; new_ref=19:27; qty=27:31; price=31:35 /10000','E':'order_ref=11:19; executed_shares=19:23; match=23:31; price from live A/F/U order','C':'executed_shares=19:23; match=23:31; printable=31; native_price=32:36 /10000; N excluded','P':'shares=20:24; stock=24:32; price=32:36 /10000; match=36:44','Q':'shares=11:19; stock=19:27; price=27:31 /10000; match=31:39','B':'match=11:19; remove previously selected print only when correction available by cutoff','timestamp':'big-endian nanoseconds since midnight bytes5:11, original ns retained'},'spec_url':SPEC_URL}

def fetch_nasdaq_prefix(output,day,symbol,cutoff,max_bytes=MAX_COMPRESSED):
 import requests
 if not 1024<=max_bytes<=MAX_COMPRESSED:raise ValueError('下载上限为1KB至8MiB')
 d=date.fromisoformat(day);filename=d.strftime('%m%d%Y')+'.NASDAQ_ITCH50.gz';url='https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/'+filename
 output=Path(output);output.mkdir(parents=True,exist_ok=False);started=time.monotonic();raw=bytearray()
 receipt={'adapter_version':ADAPTER_VERSION,'url':url,'requested_day':day,'range_requested':f'bytes=0-{max_bytes-1}','fetched_at':datetime.now(timezone.utc).isoformat(),'http_authentication':'public_no_credentials'}
 try:
  with requests.get(url,headers={'Range':receipt['range_requested']},stream=True,timeout=(10,15),allow_redirects=False) as r:
   receipt.update(status=r.status_code,headers={k:r.headers.get(k) for k in ['Content-Type','Content-Length','Content-Range','Last-Modified','Date']});r.raise_for_status()
   if r.status_code not in (200,206):raise ValueError('非可接受归档响应')
   advertised=None
   if r.status_code==206:
    match=re.fullmatch(r'bytes 0-(\d+)/(\d+)',r.headers.get('Content-Range',''))
    if not match:raise ValueError('Range响应未从归档起点开始')
    advertised,total=map(int,match.groups())
    advertised+=1
    if advertised!=min(max_bytes,total):raise ValueError('Range响应长度与请求不一致')
    if r.headers.get('Content-Length') and int(r.headers['Content-Length'])!=advertised:raise ValueError('Range与Content-Length不一致')
   for chunk in r.iter_content(65536):
    raw.extend(chunk[:max_bytes-len(raw)])
    if len(raw)>=max_bytes or time.monotonic()-started>40:break
  if advertised is not None and len(raw)!=advertised:raise ValueError('Range响应体提前结束')
  receipt.update(requested_range_received=advertised is not None and len(raw)==advertised,full_archive_received=False,bytes=len(raw),sha256=sha(raw),transport_scope='bounded_partial_archive',elapsed_seconds=round(time.monotonic()-started,3))
  (output/'raw.gzip-prefix').write_bytes(raw);(output/'receipt.json').write_text(json.dumps(receipt,indent=2))
  result=parse_itch_prefix(bytes(raw),day,symbol,cutoff);result['receipt']=receipt
  buf=io.StringIO();writer=csv.writer(buf,lineterminator='\n');writer.writerow(['id','time','price','quantity'])
  for row in result['rows']:writer.writerow([row[k] for k in ['id','time','price','quantity']])
  normalized=buf.getvalue().encode();result['canonical_csv_sha256']=sha(normalized);(output/'trades.csv').write_bytes(normalized);(output/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
  return result
 except Exception as e:
  if raw:(output/'raw.gzip-prefix').write_bytes(raw)
  receipt.update(error_type=type(e).__name__,bytes=len(raw),sha256=sha(raw));(output/'receipt.json').write_text(json.dumps(receipt,indent=2));raise
