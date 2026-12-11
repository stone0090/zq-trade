"""Reversible IVV holdings proxy, separate from official index membership."""
import csv,io,json,re,uuid
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from web import config
from web.database import get_db
from web.services.index_universe import read,sha
ID='ivv-holdings-20261005-proxy'
KIND='stock-universe-proxy'
URL='https://www.ishares.com/us/products/239726/ishares-core-s-p-500-etf/latest-holdings.csv'
SOURCE_SHA='7acd731a45be477d4233ea0645a9615358ecbf7a1eb71919bcf8bd5350948815'

def canonical(symbol):return symbol.upper().replace(' ','-').replace('.','-')
def migrate(c):
 c.executescript("""CREATE TABLE IF NOT EXISTS universe_proxy_imports(universe_id TEXT PRIMARY KEY,snapshot_id TEXT NOT NULL,active INTEGER NOT NULL,imported_at TEXT NOT NULL,revoked_at TEXT,manifest_json TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS universe_proxy_memberships(universe_id TEXT NOT NULL,stock_id TEXT NOT NULL,source_ticker TEXT NOT NULL,provider_ticker TEXT NOT NULL,evidence_json TEXT NOT NULL,created_stock INTEGER NOT NULL,paused_by_revoke INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(universe_id,source_ticker));
 CREATE TABLE IF NOT EXISTS universe_proxy_events(id TEXT PRIMARY KEY,universe_id TEXT NOT NULL,action TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS universe_manual_memberships(stock_id TEXT PRIMARY KEY,created_at TEXT NOT NULL);""")
 c.execute("CREATE TRIGGER IF NOT EXISTS immutable_proxy_source BEFORE UPDATE ON universe_proxy_imports WHEN OLD.snapshot_id!=NEW.snapshot_id OR OLD.manifest_json!=NEW.manifest_json OR OLD.universe_id!=NEW.universe_id BEGIN SELECT RAISE(ABORT,'proxy source is immutable'); END")
 c.execute("CREATE TRIGGER IF NOT EXISTS immutable_proxy_member BEFORE UPDATE ON universe_proxy_memberships WHEN OLD.universe_id!=NEW.universe_id OR OLD.stock_id!=NEW.stock_id OR OLD.source_ticker!=NEW.source_ticker OR OLD.provider_ticker!=NEW.provider_ticker OR OLD.evidence_json!=NEW.evidence_json OR OLD.created_stock!=NEW.created_stock BEGIN SELECT RAISE(ABORT,'proxy membership history is immutable'); END")
 for table in ['universe_proxy_imports','universe_proxy_memberships','universe_proxy_events']:
  c.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'proxy history is immutable'); END")
 c.execute("CREATE TRIGGER IF NOT EXISTS immutable_proxy_events_update BEFORE UPDATE ON universe_proxy_events BEGIN SELECT RAISE(ABORT,'proxy events are immutable'); END")

def load(directory):
 root=Path(directory).expanduser().resolve();hashes=json.loads(read(root/'交付文件SHA.json'));files={}
 for name,digest in hashes.items():
  path=(root/name).resolve()
  if not path.is_relative_to(root):raise ValueError('代理证据路径超出目录')
  body=read(path)
  if sha(body)!=digest:raise ValueError('代理证据指纹不一致：'+name)
  files[name]=body
 candidate=json.loads(files['临时代理导入候选.json']);reference=json.loads(files['原始CSV来源引用.json'])
 if (candidate.get('universe_id')!=ID or candidate.get('source_kind')!=KIND or candidate.get('source_url')!=URL or candidate.get('source_sha256')!=SOURCE_SHA or candidate.get('sp500_official_complete') is not False or candidate.get('official_index_membership_verified') is not False):raise ValueError('不是指定的临时IVV代理来源')
 raw=read(Path(reference['path']).expanduser().resolve())
 if sha(raw)!=SOURCE_SHA or reference['sha256']!=SOURCE_SHA or reference['source_receipt']['url']!=URL:raise ValueError('IVV原始CSV与来源引用不一致')
 files['source/ivv-holdings.raw']=raw
 text=raw.decode('utf-8-sig');lines=text.splitlines();start=next(i for i,line in enumerate(lines) if line.startswith('Ticker,Name,'))
 if next(csv.reader([lines[1]]))[1]!=candidate['holdings_date']:raise ValueError('持仓日期不匹配')
 original=[r for r in csv.DictReader(lines[start:]) if r.get('Asset Class')=='Equity' and r.get('Exchange') in ('NASDAQ','NYSE','Cboe BZX')]
 by_ticker={r['Ticker']:r for r in original};rows=candidate['securities']
 if len(original)!=504 or len(by_ticker)!=504 or len(rows)!=504 or {r['source_ticker'] for r in rows}!=set(by_ticker):raise ValueError('504上市证券与原始CSV集合不一致')
 seen=set()
 for row in rows:
  symbol=canonical(row['source_ticker']);orig=by_ticker[row['source_ticker']]
  if symbol in seen or not re.fullmatch(r'[A-Z][A-Z0-9-]{0,19}',symbol):raise ValueError('代理证券重复或符号无效')
  seen.add(symbol)
  if (row.get('provider_ticker_proposal')!=symbol or row.get('market')!='US' or row.get('name')!=orig['Name'] or row.get('exchange')!=orig['Exchange'] or row.get('asset_class')!='Equity' or row.get('universe_id')!=ID or row.get('source_kind')!=KIND or row.get('source_sha256')!=SOURCE_SHA or row.get('holdings_date')!=candidate['holdings_date'] or row.get('source_url')!=URL or row.get('sp500_official_complete') is not False or row.get('official_index_membership_verified') is not False):raise ValueError('代理行与原始来源不一致')
 verified={}
 for r in json.loads(files['四只实际行情验证.json']):
  symbol=canonical(r['source_ticker'])
  if r['source_ticker'] not in by_ticker or r['status']!='verified_actual_Yahoo_response' or r['sent_ticker']!=symbol or r['returned_symbol']!=symbol:raise ValueError('映射验证与源证券不一致')
  receipt=r['evidence']['source_receipt'];location=Path(receipt['directory']).resolve()
  if not location.is_relative_to(root):raise ValueError('映射收据路径超出目录')
  for filename,key in [('response.body','response_sha256'),('normalized.json','normalized_sha256'),('completed.json','completed_sha256')]:
   body=files.get(str((location/filename).relative_to(root)))
   if body is None:raise ValueError('供应商原件缺失')
   digest=sha(body) if filename=='response.body' else sha(json.dumps(json.loads(body),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
   if digest!=receipt[key]:raise ValueError('供应商原件与收据不一致')
  verified[symbol]=r
 if set(verified)!={'AAPL','MSFT','BRK-B','BF-B'} or {canonical(r['source_ticker']) for r in rows if r.get('mapping_verified')}!=set(verified):raise ValueError('实际映射范围不一致')
 manifest={'universe_id':ID,'source_kind':KIND,'source_url':URL,'source_sha256':SOURCE_SHA,'holdings_date':candidate['holdings_date'],'members':504,'mapping_verified':4,'sp500_official_complete':False,'files':{n:sha(v) for n,v in files.items()}}
 snapshot=sha(json.dumps(manifest,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
 return snapshot,manifest,rows,verified,files

def preview(directory):
 snapshot,m,rows,verified,files=load(directory)
 return {**{k:v for k,v in m.items() if k!='files'},'snapshot_id':snapshot,'mapping_unverified':500,'scan_started':False}

def import_snapshot(directory):
 snapshot,m,rows,verified,files=load(directory);archive=config.DATA_DIR/'universe-sources'/snapshot
 for name,body in files.items():
  path=archive/name;path.parent.mkdir(parents=True,exist_ok=True)
  if path.exists():
   if sha(read(path))!=sha(body):raise ValueError('已归档代理证据被修改')
  else:
   temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.partial');temp.write_bytes(body);temp.replace(path)
 m['archive']=str(archive);now=datetime.now().isoformat();added=0;reused=0
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM universe_proxy_imports WHERE universe_id=?',(ID,)).fetchone()
  if old:
   if old['snapshot_id']!=snapshot:raise ValueError('同一代理ID不可覆盖原始快照')
   if old['active']:return {'universe_id':ID,'created':False,'added':0,'reused':504,'scan_started':False}
   c.execute('UPDATE universe_proxy_imports SET active=1,revoked_at=NULL WHERE universe_id=?',(ID,))
   c.execute("UPDATE stocks SET monitoring_state='enabled',updated_at=? WHERE id IN (SELECT stock_id FROM universe_proxy_memberships WHERE universe_id=? AND paused_by_revoke=1) AND monitoring_state='paused' AND updated_at=? AND NOT EXISTS(SELECT 1 FROM universe_manual_memberships a WHERE a.stock_id=stocks.id)",(now,ID,old['revoked_at']))
   c.execute('UPDATE universe_proxy_memberships SET paused_by_revoke=0 WHERE universe_id=?',(ID,))
  else:
   known={}
   for r in c.execute("SELECT id,symbol FROM stocks WHERE market='us' AND end_date IS NULL"):
    symbol=canonical(r['symbol'])
    if symbol in known:raise ValueError('已有美股类别符号重复，请先核查')
    known[symbol]=r['id']
   c.execute('INSERT INTO universe_proxy_imports VALUES(?,?,1,?,NULL,?)',(ID,snapshot,now,json.dumps(m,ensure_ascii=False)))
   for r in rows:
    symbol=canonical(r['source_ticker']);created=symbol not in known
    if created:
     known[symbol]=uuid.uuid4().hex;added+=1
     c.execute("INSERT INTO stocks(id,symbol,symbol_name,market,monitoring_state,status,source_type,created_at,updated_at) VALUES(?,?,?,'us','enabled','pending',?,?,?)",(known[symbol],symbol,r['name'],KIND,now,now))
    else:reused+=1
    proof={**r,'market':'us','code':symbol,'index_label':'IVV临时代理（非正式标普500）','index':ID,'data_time':m['holdings_date'],'retrieved_utc':r['fetched_utc'],'membership_effective_date':None,'quote_symbol_proposal':symbol,'actual_provider_mapping':{'verified':symbol in verified,'provider_symbol':symbol if symbol in verified else None,'receipt':verified[symbol]['evidence']['source_receipt'] if symbol in verified else None},'not_GT':True}
    c.execute('INSERT INTO universe_proxy_memberships(universe_id,stock_id,source_ticker,provider_ticker,evidence_json,created_stock) VALUES(?,?,?,?,?,?)',(ID,known[symbol],r['source_ticker'],symbol,json.dumps(proof,ensure_ascii=False),int(created)))
  day=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
  if c.execute('SELECT 1 FROM scan_daily_batches WHERE day=?',(day,)).fetchone():
   c.execute("INSERT OR IGNORE INTO scan_daily_targets(day,stock_id) SELECT ?,p.stock_id FROM universe_proxy_memberships p JOIN stocks s ON s.id=p.stock_id WHERE p.universe_id=? AND s.monitoring_state='enabled' AND s.end_date IS NULL",(day,ID))
   c.execute("UPDATE scan_daily_targets SET state='pending' WHERE day=? AND state='cancelled' AND stock_id IN (SELECT p.stock_id FROM universe_proxy_memberships p JOIN stocks s ON s.id=p.stock_id WHERE p.universe_id=? AND s.monitoring_state='enabled')",(day,ID))
   c.execute('UPDATE scan_daily_batches SET total=(SELECT COUNT(*) FROM scan_daily_targets WHERE day=?) WHERE day=?',(day,day))
  c.execute('INSERT INTO universe_proxy_events VALUES(?,?,?,?)',(uuid.uuid4().hex,ID,'reactivated' if old else 'imported',now))
  from web.services.source_tags import sync
  sync(c)
 return {'universe_id':ID,'created':not bool(old),'added':added,'reused':reused,'members':504,'scan_started':False}

def revoke():
 now=datetime.now().isoformat()
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT active FROM universe_proxy_imports WHERE universe_id=?',(ID,)).fetchone()
  if not row or not row[0]:return {'universe_id':ID,'revoked':False,'paused_exclusive':0}
  ids=[r[0] for r in c.execute("SELECT p.stock_id FROM universe_proxy_memberships p JOIN stocks s ON s.id=p.stock_id WHERE p.universe_id=? AND p.created_stock=1 AND s.source_type=? AND s.monitoring_state='enabled' AND NOT EXISTS(SELECT 1 FROM universe_manual_memberships a WHERE a.stock_id=p.stock_id) AND NOT EXISTS(SELECT 1 FROM universe_index_memberships a WHERE a.stock_id=p.stock_id) AND NOT EXISTS(SELECT 1 FROM universe_proxy_memberships q JOIN universe_proxy_imports i ON i.universe_id=q.universe_id WHERE q.stock_id=p.stock_id AND q.universe_id!=? AND i.active=1)",(ID,KIND,ID))]
  from web.services.instrument_membership import deactivate
  for sid in ids:
   deactivate(c,sid,now,stop_daily=True)
   c.execute("UPDATE stocks SET monitoring_state='paused',next_scan_at=NULL,updated_at=? WHERE id=?",(now,sid));c.execute('UPDATE universe_proxy_memberships SET paused_by_revoke=1 WHERE universe_id=? AND stock_id=?',(ID,sid))
  c.execute('UPDATE universe_proxy_imports SET active=0,revoked_at=? WHERE universe_id=?',(now,ID))
  c.execute('INSERT INTO universe_proxy_events VALUES(?,?,?,?)',(uuid.uuid4().hex,ID,'revoked',now))
  from web.services.source_tags import sync
  sync(c)
 return {'universe_id':ID,'revoked':True,'paused_exclusive':len(ids),'stocks_deleted':0}

def sources(c,ids):
 if not ids:return {}
 out={}
 for r in c.execute('SELECT p.stock_id,p.evidence_json FROM universe_proxy_memberships p JOIN universe_proxy_imports i ON i.universe_id=p.universe_id WHERE i.active=1 AND p.stock_id IN ('+','.join('?' for _ in ids)+')',ids):out.setdefault(r['stock_id'],[]).append(json.loads(r['evidence_json']))
 return out

def status(c):
 row=c.execute('SELECT * FROM universe_proxy_imports WHERE universe_id=?',(ID,)).fetchone()
 if not row:return {'active':False,'members':0,'universe_id':ID,'source_kind':KIND,'sp500_official_complete':False}
 m=json.loads(row['manifest_json']);return {**{k:v for k,v in m.items() if k not in ('files','archive')},'active':bool(row['active']),'snapshot_id':row['snapshot_id'],'mapping_unverified':500,'members':504 if row['active'] else 0,'retained_evidence_members':504}
