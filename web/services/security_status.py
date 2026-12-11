"""Evidence-backed tradability, independent of memberships and historical GT."""
import hashlib,json,uuid
from datetime import datetime,date
from pathlib import Path
from zoneinfo import ZoneInfo
from web import config
from web.database import get_db
SOURCE=Path('/Users/stone/Documents/Work/交易体系研究/协调/M65行情缺口601198核查')
SHA='cd1b0a96430403ec82519e8addad110300e34211e2bb86d18d358d76b1b249c6'
URL='https://static.cninfo.com.cn/finalpage/2026-09-12/1225559792.PDF'

def migrate(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS security_status_evidence(id TEXT PRIMARY KEY,symbol TEXT NOT NULL,market TEXT NOT NULL,status TEXT NOT NULL,effective_from TEXT NOT NULL,last_trading_day TEXT,source_url TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_path TEXT NOT NULL,reviewer TEXT NOT NULL,statement TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE TRIGGER IF NOT EXISTS security_evidence_no_update BEFORE UPDATE ON security_status_evidence BEGIN SELECT RAISE(ABORT,'immutable security evidence'); END;
 CREATE TRIGGER IF NOT EXISTS security_evidence_no_delete BEFORE DELETE ON security_status_evidence BEGIN SELECT RAISE(ABORT,'immutable security evidence'); END;''')

def state(c,sid):
 if not c.execute("SELECT 1 FROM sqlite_master WHERE name='security_status_evidence'").fetchone():return None
 stock=c.execute('SELECT symbol,market FROM stocks WHERE id=?',(sid,)).fetchone()
 if not stock:return None
 today=datetime.now(ZoneInfo({'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}[stock['market']])).date().isoformat()
 row=c.execute('SELECT * FROM security_status_evidence WHERE symbol=? AND market=? AND effective_from<=? ORDER BY effective_from DESC,rowid DESC LIMIT 1',(*stock,today)).fetchone()
 if not row:return None
 evidence=dict(row)
 try:verified=hashlib.sha256(Path(evidence['source_path']).read_bytes()).hexdigest()==evidence['source_sha256']
 except OSError:verified=False
 evidence['source_verified']=verified
 evidence['declared_status']=evidence['status']
 if not verified:evidence['status']='evidence_unverified'
 return evidence

def blocked(c,sid):
 evidence=state(c,sid)
 return bool(evidence and evidence['status'] in ('suspended','evidence_unverified'))

def require_analysis(c,stock,purpose):
 evidence=state(c,stock['id'])
 if not evidence or evidence['status'] not in ('suspended','evidence_unverified'):return
 cutoff=stock['end_date']
 if purpose=='scan' or not cutoff or not evidence['last_trading_day'] or str(cutoff)[:10]>evidence['last_trading_day']:
  raise ValueError(('已证实停牌' if evidence['status']=='suspended' else '证券状态来源证据待核')+'；仅允许明确截止最后交易日 '+str(evidence['last_trading_day'])+' 或更早的历史分析')

def apply(symbol,market,status,effective_from,last_trading_day,source_path,source_sha256,source_url,reviewer,statement):
 if status not in ('suspended','tradable') or market not in ('cn','hk','us'):raise ValueError('证券状态或市场无效')
 date.fromisoformat(effective_from)
 today=datetime.now(ZoneInfo({'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}[market])).date().isoformat()
 if effective_from>today:raise ValueError('暂不接受未来生效状态；生效日之后须明确复核并重新提交证据')
 if last_trading_day:
  date.fromisoformat(last_trading_day)
  if last_trading_day>=effective_from:raise ValueError('最后交易日必须早于停牌生效日')
 if status=='suspended' and not last_trading_day:raise ValueError('停牌证据必须明确最后交易日')
 if not reviewer.strip() or not statement.strip() or not source_url.startswith('https://'):raise ValueError('必须提供明确复核者、公告结论与来源')
 path=Path(source_path).resolve()
 if not path.is_relative_to(SOURCE.resolve()) and not path.is_relative_to((config.DATA_DIR/'security-sources').resolve()):raise ValueError('证据文件须在指定来源目录')
 body=path.read_bytes()
 if hashlib.sha256(body).hexdigest()!=source_sha256:raise ValueError('公告SHA不匹配')
 archive=config.DATA_DIR/'security-sources'/source_sha256
 archive.mkdir(parents=True,exist_ok=True);saved=archive/'source.bin'
 if saved.exists() and saved.read_bytes()!=body:raise ValueError('封存来源冲突')
 if not saved.exists():saved.write_bytes(body)
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute('SELECT * FROM security_status_evidence WHERE symbol=? AND market=? ORDER BY effective_from DESC,rowid DESC LIMIT 1',(symbol,market)).fetchone()
  if old and old['source_sha256']==source_sha256:
   if (old['status'],old['effective_from'],old['last_trading_day'])!=(status,effective_from,last_trading_day):raise ValueError('同一公告不能改写状态；恢复须新明确证据')
   return dict(old)
  if old and effective_from<=old['effective_from']:raise ValueError('状态变更须更新且更晚的证据')
  now=datetime.now().isoformat();ident=uuid.uuid4().hex
  c.execute('INSERT INTO security_status_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(ident,symbol,market,status,effective_from,last_trading_day,source_url,source_sha256,str(saved),reviewer,statement,now))
  ids=[r[0] for r in c.execute('SELECT id FROM stocks WHERE symbol=? AND market=? AND end_date IS NULL',(symbol,market))]
  from web.services.opportunities import expire
  for sid in ids:
   if blocked(c,sid):
    # Keep memberships, monitoring state, frozen results and GT intact.
    c.execute("UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message='已证实停牌' WHERE stock_id=? AND state IN ('queued','running')",(now,sid))
    c.execute('UPDATE stocks SET analysis_task_id=NULL WHERE id=?',(sid,))
    c.execute("UPDATE scan_daily_targets SET state='suspended',retry_at=NULL,error='已证实连续停牌' WHERE stock_id=? AND state IN ('pending','failed','queued','cancelled')",(sid,))
    c.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_until>?',(sid,now));expire(c,sid,now)
   elif status=='tradable':
    c.execute("UPDATE scan_daily_targets SET state='pending',retry_at=NULL,error=NULL WHERE stock_id=? AND state='suspended'",(sid,))
  return dict(c.execute('SELECT * FROM security_status_evidence WHERE id=?',(ident,)).fetchone())

def import_601198():
 return apply('601198','cn','suspended','2026-09-15','2026-09-14',str(SOURCE/'巨潮公司公告.pdf'),SHA,URL,'M65公司公告原文与实际最后交易日核查','公告2026-056：9月15日起连续停牌直至终止上市；未据此认定终止上市已经完成')
