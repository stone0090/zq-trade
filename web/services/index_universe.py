"""Explicit local official snapshot import. Import never starts quote/model work."""
import hashlib,json,re,uuid
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from web import config
from web.database import get_db
INDEXES={'hsi':('恒生指数','hk',95,'hsi-constituents.raw','www.hsi.com.hk'),
         'hstech':('恒生科技指数','hk',30,'hstech-constituents.raw','www.hsi.com.hk'),
         'csi500':('中证500','cn',500,'csi500-static.raw','oss-ch.csindex.com.cn')}

def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):
 data=path.read_bytes()
 if len(data)>16*1024*1024:raise ValueError('来源文件过大')
 return data

def migrate(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS universe_index_imports(
 id TEXT PRIMARY KEY,imported_at TEXT NOT NULL,archive TEXT NOT NULL,manifest_json TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS universe_index_memberships(
 import_id TEXT NOT NULL,index_code TEXT NOT NULL,stock_id TEXT NOT NULL,
 market TEXT NOT NULL,symbol TEXT NOT NULL,evidence_json TEXT NOT NULL,
 PRIMARY KEY(import_id,index_code,market,symbol));
 CREATE INDEX IF NOT EXISTS universe_index_stock ON universe_index_memberships(stock_id,import_id);
 ''')
 for table in ['universe_index_imports','universe_index_memberships']:
  for operation in ['UPDATE','DELETE']:
   c.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'index source history is immutable'); END")

def load(directory,mapping_directory=None):
 root=Path(directory).expanduser().resolve();files={};members=[];union={}
 def take(name):
  raw=read(root/name);files['membership/'+name]=raw;return raw
 hashes=json.loads(read(root/'交付文件SHA.json'))
 for name in ['仅官方三类导入候选.json',*[k+'-normalized.json' for k in INDEXES],*[v[3] for v in INDEXES.values()]]:
  raw=take(name)
  if hashes.get(name)!=sha(raw):raise ValueError('成分资料指纹不一致：'+name)
 candidate=json.loads(files['membership/仅官方三类导入候选.json'])
 if set(candidate.get('included_indexes',[]))!=set(INDEXES) or candidate.get('excluded_target_index')!='sp500':raise ValueError('仅接收三类官方指数，标普代理不可混入')
 for index,(label,market,count,raw_name,host) in INDEXES.items():
  rows=json.loads(files['membership/'+index+'-normalized.json'])
  if not isinstance(rows,list) or len(rows)!=count:raise ValueError('成分数量不匹配：'+index)
  seen=set()
  for r in rows:
   code=r.get('code');url=urlsplit(r.get('source_url',''))
   if r.get('market','').lower()!=market or not isinstance(code,str) or not re.fullmatch(r'\d{5}' if market=='hk' else r'\d{6}',code):raise ValueError('市场或规范代码不匹配')
   if code in seen:raise ValueError('同指数代码重复')
   seen.add(code)
   if r.get('index')!=index or r.get('source_kind')!='index_provider_direct' or url.scheme!='https' or url.hostname!=host or url.username or url.password:raise ValueError('不是已支持的官方指数来源')
   if r.get('source_sha256')!=sha(files['membership/'+raw_name]) or not r.get('retrieved_utc') or not r.get('data_time'):raise ValueError('缺少源指纹或快照时间')
   key=(market,code);union.setdefault(key,set()).add(index);members.append({**r,'market':market,'index_label':label})
 expected={(str(r['market']).lower(),r['code']):set(r['memberships']) for r in candidate['securities']}
 if len(candidate['securities'])!=605 or len(union)!=605 or expected!=union:raise ValueError('官方并集与成员关系不一致')
 mapping={}
 if mapping_directory:
  mr=Path(mapping_directory).expanduser().resolve();mh=json.loads(read(mr/'实际证据SHA.json'))
  for name,digest in mh.items():
   rel=Path(name)
   if rel.is_absolute() or '..' in rel.parts:raise ValueError('映射证据路径无效')
   path=(mr/rel).resolve()
   if not path.is_relative_to(mr):raise ValueError('映射证据超出目录')
   raw=read(path)
   if sha(raw)!=digest:raise ValueError('映射证据指纹不一致：'+name)
   files['mapping/'+name]=raw
  results=json.loads(files['mapping/逐标的验证结果.json'])
  for row in results:
   key=(row['market'],row['code']);receipt=row['receipt']['source_receipt'];location=Path(receipt['directory']).resolve()
   if key not in union or not location.is_relative_to(mr):raise ValueError('映射结果与官方证券不匹配')
   if row['status']!='success_actual_completed_hourly_bars' or row.get('actual_provider_mapping_verified') is not True:continue
   for name,keyname in [('response.body','response_sha256'),('normalized.json','normalized_sha256'),('completed.json','completed_sha256')]:
    source='mapping/'+str((location/name).relative_to(mr))
    body=files.get(source)
    if body is None:raise ValueError('映射来源原件缺失')
    if name=='response.body':actual=sha(body)
    else:actual=sha(json.dumps(json.loads(body),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
    if actual!=receipt[keyname]:raise ValueError('供应商原件与映射收据不一致')
   index_row=next((r for r in members if (r['market'],r['code'],r['index'])==(*key,row['index'])),None)
   if not index_row or index_row['source_sha256']!=row['membership_source_sha256']:raise ValueError('映射与成分源指纹不一致')
   mapping[key]={'verified':True,'provider_symbol':row['verified_provider_symbol'],'verified_at':row['finished_utc'],
                 'receipt':receipt,'results_sha256':sha(files['mapping/逐标的验证结果.json'])}
 manifest={'schema_version':1,'indexes':list(INDEXES),'securities':605,'memberships':625,'excluded':['sp500','IVV proxy'],
           'files':{name:sha(raw) for name,raw in sorted(files.items())},'mapping_verified_securities':len(mapping),
           'mapping_scope':'observed provider response only; not all providers or future availability'}
 ident=sha(json.dumps(manifest,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
 return ident,manifest,members,mapping,files

def preview(directory,mapping_directory=None):
 ident,manifest,members,mapping,files=load(directory,mapping_directory)
 return {'snapshot_id':ident,'securities':605,'memberships':625,'indexes':[{'index':k,'label':v[0],'count':v[2],'data_times':sorted({r['data_time'] for r in members if r['index']==k})} for k,v in INDEXES.items()],
         'mapping_verified':len(mapping),'mapping_unverified':605-len(mapping),'sp500_official_complete':False,'scan_started':False}

def import_snapshot(directory,mapping_directory=None):
 ident,manifest,members,mapping,files=load(directory,mapping_directory)
 archive=config.DATA_DIR/'universe-sources'/ident
 archive.mkdir(parents=True,exist_ok=True)
 for name,body in files.items():
  path=archive/name;path.parent.mkdir(parents=True,exist_ok=True)
  if path.exists():
   if sha(read(path))!=sha(body):raise ValueError('已归档来源被修改')
  else:
   temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.partial');temp.write_bytes(body);temp.replace(path)
 manifest['archive']=str(archive)
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute('SELECT 1 FROM universe_index_imports WHERE id=?',(ident,)).fetchone()
  if old:return {'snapshot_id':ident,'created':False,'added':0,'securities':605,'scan_started':False}
  # Resolve equivalent existing codes without changing user membership/state.
  known={};official_keys={(r['market'],r['code']) for r in members}
  for r in c.execute('SELECT id,symbol,market FROM stocks WHERE end_date IS NULL'):
   code=r['symbol'].zfill(5) if r['market']=='hk' and r['symbol'].isdigit() else r['symbol']
   key=(r['market'],code)
   if key in known and key in official_keys:raise ValueError('已有品种规范代码重复，请先核查')
   known[key]=r['id']
  now=datetime.now().isoformat();added=0
  for r in members:
   key=(r['market'],r['code'])
   if key in known:continue
   sid=uuid.uuid4().hex;known[key]=sid;added+=1
   c.execute("INSERT INTO stocks(id,symbol,symbol_name,market,monitoring_state,status,created_at,updated_at,source_type) VALUES(?,?,?,?,'enabled','pending',?,?,'official_index')",(sid,r['code'],r['name'],r['market'],now,now))
  c.execute('INSERT INTO universe_index_imports VALUES(?,?,?,?)',(ident,now,str(archive),json.dumps(manifest,ensure_ascii=False)))
  for r in members:
   proof={**r,'actual_provider_mapping':mapping.get((r['market'],r['code']),{'verified':False}),
          'quote_symbol_proposal_verified':bool(mapping.get((r['market'],r['code']),{}).get('provider_symbol')==r['quote_symbol_proposal']),
          'membership_effective_date':r.get('membership_effective_date'),'not_GT':True}
   c.execute('INSERT INTO universe_index_memberships VALUES(?,?,?,?,?,?)',(ident,r['index'],known[(r['market'],r['code'])],r['market'],r['code'],json.dumps(proof,ensure_ascii=False)))
  from web.services.source_tags import sync
  sync(c)
 return {'snapshot_id':ident,'created':True,'added':added,'securities':605,'memberships':625,'scan_started':False}

def current_id(c):
 row=c.execute('SELECT id FROM universe_index_imports ORDER BY imported_at DESC,rowid DESC LIMIT 1').fetchone()
 return row[0] if row else None

def sources(c,stock_ids):
 ident=current_id(c)
 if not ident or not stock_ids:return {}
 out={}
 for r in c.execute('SELECT * FROM universe_index_memberships WHERE import_id=? AND stock_id IN ('+','.join('?' for _ in stock_ids)+') ORDER BY index_code',[ident,*stock_ids]):
  proof=json.loads(r['evidence_json']);out.setdefault(r['stock_id'],[]).append(proof)
 return out

def status(c):
 if not c.in_transaction:c.execute('BEGIN')
 ident=current_id(c);day=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
 total=c.execute("SELECT COUNT(*) FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL").fetchone()[0]
 prepared=c.execute("SELECT COUNT(*) FROM scan_daily_targets d JOIN stocks s ON s.id=d.stock_id WHERE d.day=? AND d.state='completed' AND s.monitoring_state='enabled' AND s.end_date IS NULL",(day,)).fetchone()[0]
 out={'snapshot_id':ident,'enabled_universe':total,'prepared_today':prepared,'day':day,'sp500_official_complete':False,'indexes':[], 'scan_started_by_import':False}
 states={r[0]:r[1] for r in c.execute("SELECT d.state,COUNT(*) FROM scan_daily_targets d JOIN stocks s ON s.id=d.stock_id WHERE d.day=? AND s.monitoring_state='enabled' AND s.end_date IS NULL GROUP BY d.state",(day,))}
 awaiting=c.execute("SELECT COUNT(*) FROM scan_daily_targets d JOIN scan_results r ON r.id=d.result_id JOIN stocks s ON s.id=d.stock_id WHERE d.day=? AND d.state='completed' AND s.monitoring_state='enabled' AND s.end_date IS NULL AND json_extract(r.result_json,'$.score_card.joint_judgement.decision')='UNKNOWN'",(day,)).fetchone()[0]
 from web.services.runtime_settings import integer
 exhausted=c.execute("SELECT COUNT(*) FROM scan_daily_targets d JOIN stocks s ON s.id=d.stock_id WHERE d.day=? AND d.state='failed' AND d.failures>=? AND s.monitoring_state='enabled' AND s.end_date IS NULL",(day,integer(c,'scan_daily_max_attempts'))).fetchone()[0]
 out['daily_coverage']={'targets':sum(states.values()),'prepared':prepared,'visual_pending':awaiting,'failed':states.get('failed',0),'retry_exhausted':exhausted,'queued':states.get('queued',0),'suspended':states.get('suspended',0),'unprocessed':max(0,total-prepared-states.get('failed',0)-states.get('queued',0)-states.get('suspended',0)),'dispatch_limit_per_minute':20}
 if not ident:return out
 rows=[dict(r) for r in c.execute('SELECT * FROM universe_index_memberships WHERE import_id=?',(ident,))]
 out.update(imported_securities=len({(r['market'],r['symbol']) for r in rows}),memberships=len(rows),
            actual_mapping_verified=len({(r['market'],r['symbol']) for r in rows if json.loads(r['evidence_json'])['actual_provider_mapping']['verified']}))
 for index,spec in INDEXES.items():
  selected=[r for r in rows if r['index_code']==index];proof=json.loads(selected[0]['evidence_json']);ids={r['stock_id'] for r in selected}
  enabled={r[0] for r in c.execute("SELECT id FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL")}
  done={r[0] for r in c.execute("SELECT stock_id FROM scan_daily_targets WHERE day=? AND state='completed'",(day,))}
  out['indexes'].append({'index':index,'label':spec[0],'members':len(selected),'enabled':len(ids&enabled),'prepared_today':len(ids&enabled&done),'source_url':proof['source_url'],'source_sha256':proof['source_sha256'],'data_time':proof['data_time'],'retrieved_utc':proof['retrieved_utc'],'membership_effective_date':proof['membership_effective_date']})
 return out
