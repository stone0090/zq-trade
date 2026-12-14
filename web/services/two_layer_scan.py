"""Persistent daily coverage and next-session focus; no model or broker claims."""
import json,uuid,time,logging
logger=logging.getLogger(__name__)
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from web.database import get_db

def research_task(conn,task):
 """Purpose comes from the durable run, including older research parents."""
 run=conn.execute('SELECT source FROM scan_runs WHERE id=?',(task.get('scan_run_id'),)).fetchone()
 return bool(run and run[0]=='research_manual')

def next_focus_tick(valid_from, finished_at, interval_minutes):
 """First future session-anchored slot. Skip missed slots, never catch up."""
 start=datetime.fromisoformat(valid_from);finished=datetime.fromisoformat(finished_at)
 step=timedelta(minutes=interval_minutes)
 if step<=timedelta(0):raise ValueError('复查周期必须大于零')
 if finished<start:return start.isoformat()
 return (start+((finished-start)//step+1)*step).isoformat()

def migrate(conn):
 from web.services.scan_context import migrate as migrate_context
 migrate_context(conn)
 conn.executescript('''CREATE TABLE IF NOT EXISTS scan_daily_batches(day TEXT PRIMARY KEY,created_at TEXT NOT NULL,total INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS scan_daily_targets(day TEXT NOT NULL,stock_id TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',result_id TEXT,retry_at TEXT,error TEXT,PRIMARY KEY(day,stock_id));
 CREATE TABLE IF NOT EXISTS scan_run_layers(run_id TEXT PRIMARY KEY,layer TEXT NOT NULL,day TEXT);
 CREATE TABLE IF NOT EXISTS scan_focus(stock_id TEXT NOT NULL,result_id TEXT NOT NULL,selected_at TEXT NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT NOT NULL,next_check_at TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(stock_id,valid_from));''')

 # Preserve any earlier one-row-per-stock focus data while allowing today and
 # tomorrow to coexist. No GT, stocks, or source history is rewritten.
 info={r[1]:r[5] for r in conn.execute('PRAGMA table_info(scan_focus)')}
 if not info.get('valid_from'):
  conn.executescript("""ALTER TABLE scan_focus RENAME TO scan_focus_v1;
  CREATE TABLE scan_focus(stock_id TEXT NOT NULL,result_id TEXT NOT NULL,selected_at TEXT NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT NOT NULL,next_check_at TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(stock_id,valid_from));
  INSERT INTO scan_focus SELECT * FROM scan_focus_v1;
  DROP TABLE scan_focus_v1;""")
 if 'failures' not in {r[1] for r in conn.execute('PRAGMA table_info(scan_daily_targets)')}:
  conn.execute('ALTER TABLE scan_daily_targets ADD COLUMN failures INTEGER NOT NULL DEFAULT 0')
 conn.execute('CREATE TABLE IF NOT EXISTS scan_sweep_history(id TEXT PRIMARY KEY,started_at TEXT NOT NULL,finished_at TEXT NOT NULL,duration_ms INTEGER NOT NULL,state TEXT NOT NULL,result_json TEXT,error TEXT)')
 conn.execute('CREATE TABLE IF NOT EXISTS scan_condition_states(task_id TEXT PRIMARY KEY,result_id TEXT,stock_id TEXT NOT NULL,stage TEXT NOT NULL,assessment_json TEXT NOT NULL,created_at TEXT NOT NULL)')
 conn.execute('CREATE TABLE IF NOT EXISTS scan_daily_dispatch_budget(minute TEXT PRIMARY KEY,reserved INTEGER NOT NULL)')

def sweep_history(conn,limit=20):
 rows=conn.execute('SELECT * FROM scan_sweep_history ORDER BY rowid DESC LIMIT ?', (limit,)).fetchall()
 return [{**dict(row),'result':json.loads(row['result_json']) if row['result_json'] else None} for row in rows]

def daily_start(day=None):
 day=day or datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE')
  ids=[r[0] for r in c.execute("SELECT id FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL")]
  c.execute('INSERT OR IGNORE INTO scan_daily_batches VALUES(?,?,?)',(day,datetime.now().isoformat(),len(ids)))
  # Full manual preparation and the daily scheduled boundary reconcile additions.
  # Never replace a completed result or clear an existing failure/retry ledger.
  c.executemany('INSERT OR IGNORE INTO scan_daily_targets(day,stock_id) VALUES(?,?)',[(day,x) for x in ids])
  c.execute('UPDATE scan_daily_batches SET total=(SELECT COUNT(*) FROM scan_daily_targets WHERE day=?) WHERE day=?',(day,day))
 return day

def daily_pending(day):
 now=datetime.now().isoformat()
 with get_db() as c:
  c.execute("UPDATE scan_daily_targets SET state='cancelled' WHERE day=? AND state!='completed' AND NOT EXISTS (SELECT 1 FROM stocks s WHERE s.id=scan_daily_targets.stock_id AND s.monitoring_state='enabled' AND s.end_date IS NULL)",(day,))
  c.execute("UPDATE scan_daily_targets SET state='pending' WHERE day=? AND state='cancelled' AND EXISTS (SELECT 1 FROM stocks s WHERE s.id=scan_daily_targets.stock_id AND s.monitoring_state='enabled' AND s.end_date IS NULL)",(day,))
  from web.services.security_status import blocked
  for target in c.execute('SELECT stock_id,state FROM scan_daily_targets WHERE day=?',(day,)).fetchall():
   if blocked(c,target['stock_id']):
    c.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_until>?',(target['stock_id'],now))
   if blocked(c,target['stock_id']) and target['state']!='completed':
    c.execute("UPDATE scan_daily_targets SET state='suspended',retry_at=NULL,error='停牌或来源证据待核，停止实时重试' WHERE day=? AND stock_id=?",(day,target['stock_id']))
   elif not blocked(c,target['stock_id']) and target['state']=='suspended':
    c.execute("UPDATE scan_daily_targets SET state='pending',retry_at=NULL,error=NULL WHERE day=? AND stock_id=?",(day,target['stock_id']))
  # Crash recovery never treats queued work as completed.
  c.execute("""UPDATE scan_daily_targets SET state='pending' WHERE day=? AND state='queued' AND NOT EXISTS
  (SELECT 1 FROM analysis_tasks t JOIN scan_run_layers l ON l.run_id=t.scan_run_id WHERE l.day=scan_daily_targets.day AND t.stock_id=scan_daily_targets.stock_id AND t.state IN ('queued','running'))""",(day,))
  from web.services.runtime_settings import integer
  return [r[0] for r in c.execute("""SELECT d.stock_id FROM scan_daily_targets d JOIN stocks s ON s.id=d.stock_id
  WHERE d.day=? AND d.state IN ('pending','failed') AND (d.retry_at IS NULL OR d.retry_at<=?) AND d.failures<? AND s.monitoring_state='enabled' AND s.end_date IS NULL""",(day,now,integer(c,'scan_daily_max_attempts')))]

def prepare_daily(stock_ids=None):
 """Normal manual entry: resume the daily batch, or explicitly refresh a selection.

 A selected recheck uses the same frozen task context and visual review as the
 scheduled daily screen. Newly enabled selections may extend today's coverage;
 existing completed results remain immutable and are never entry permission.
 """
 from web.services.scanner import submit_scan
 if stock_ids is not None:
  stock_ids=list(dict.fromkeys(stock_ids))
  if not stock_ids:raise ValueError('请至少选择一个启用品种')
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE')
  rows=c.execute("SELECT id FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL").fetchall()
  enabled={r[0] for r in rows}
  if stock_ids is not None and not set(stock_ids)<=enabled:
   raise ValueError('部分品种不存在、未启用或属于历史标注；请分别操作')
  day=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
  c.execute('INSERT OR IGNORE INTO scan_daily_batches VALUES(?,?,?)',(day,datetime.now().isoformat(),len(enabled)))
  # First manual call freezes the same full coverage as daily_start. Explicit
  # selected rechecks can enroll a newly enabled instrument without rewriting
  # old result IDs or discarding failed/pending work.
  targets=enabled if stock_ids is None or not c.execute('SELECT 1 FROM scan_daily_targets WHERE day=? LIMIT 1',(day,)).fetchone() else stock_ids
  c.executemany('INSERT OR IGNORE INTO scan_daily_targets(day,stock_id) VALUES(?,?)',[(day,sid) for sid in targets])
  c.execute('UPDATE scan_daily_batches SET total=(SELECT COUNT(*) FROM scan_daily_targets WHERE day=?) WHERE day=?',(day,day))
 ids=stock_ids if stock_ids is not None else daily_pending(day)
 out=submit_scan(ids,layer='daily',day=day) if ids else {'submitted':0,'total':0,'skipped':0,'errors':0}
 return {**out,'day':day,'evaluation_stage':'daily_pool','selected_recheck':stock_ids is not None}

def prepare_attention(stock_ids=None):
 """Ordinary manual reanalysis; independent from the visual research queue."""
 from web.services.scanner import submit_scan
 if stock_ids is not None:
  stock_ids=list(dict.fromkeys(stock_ids))
  if not stock_ids:raise ValueError('请至少选择一个启用品种')
  with get_db() as c:
   enabled={r[0] for r in c.execute("SELECT id FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL")}
  if not set(stock_ids)<=enabled:raise ValueError('部分品种不存在、未启用或属于历史标注；请分别操作')
 day=daily_start()
 ids=stock_ids if stock_ids is not None else daily_pending(day)
 out=submit_scan(ids,layer='attention',day=day) if ids else {'submitted':0,'total':0,'skipped':0,'errors':0}
 return {**out,'day':day,'evaluation_stage':'entry_review','schedule':'attention-v4','selected_recheck':stock_ids is not None}

def record(conn,task,result_id,result,now):
 if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='scan_run_layers'").fetchone():return 'legacy'
 layer=conn.execute('SELECT layer,day FROM scan_run_layers WHERE run_id=?',(task.get('scan_run_id'),)).fetchone()
 if not layer:return 'legacy'
 kind=layer['layer']
 from web.services.scan_conditions import save as save_conditions
 condition_state=save_conditions(conn,task,result_id,result,kind,now)
 if research_task(conn,task):
  condition_state['usage']='research'
  condition_state['normal_pool_eligible']=False
  conn.execute('UPDATE scan_condition_states SET assessment_json=? WHERE task_id=?',(json.dumps(condition_state,ensure_ascii=False),task['id']))
  return 'research'
 active=conn.execute("SELECT monitoring_state,end_date FROM stocks WHERE id=?",(task['stock_id'],)).fetchone()
 from web.services.security_status import blocked
 suspended=blocked(conn,task['stock_id'])
 if suspended or not active or active['monitoring_state']!='enabled' or active['end_date'] is not None:
  condition_state.update(state='UNKNOWN',normal_pool_eligible=False,unknown_items=[*condition_state.get('unknown_items',[]),'security_unavailable' if suspended else 'instrument_disabled'])
  conn.execute('UPDATE scan_condition_states SET assessment_json=? WHERE result_id=?',(json.dumps(condition_state,ensure_ascii=False),result_id))
  if kind in ('daily','attention'):conn.execute("UPDATE scan_daily_targets SET state=? WHERE day=? AND stock_id=? AND state!='completed'",('suspended' if suspended else 'cancelled',layer['day'],task['stock_id']))
  return kind
 if kind=='attention':
  conn.execute("UPDATE scan_daily_targets SET state='completed',result_id=?,retry_at=NULL,error=NULL,failures=0 WHERE day=? AND stock_id=?",(result_id,layer['day'],task['stock_id']))
  return kind
 from core.release_evidence import release_review
 release=release_review(result.get('score_card') or {},(result.get('grades') or {}).get('sf_grade'))
 release_blocked=release['required'] and (release['status']!='verified' or (result.get('grades') or {}).get('sf_grade')=='3rd')
 if kind=='daily':
  conn.execute("UPDATE scan_daily_targets SET state='completed',result_id=?,retry_at=NULL,error=NULL,failures=0 WHERE day=? AND stock_id=?",(result_id,layer['day'],task['stock_id']))
  from core.decision import alert_eligibility
  from web.services.market_clock import calendar
  market=result['market'];zone=ZoneInfo({'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}[market]);stamp=datetime.fromisoformat(result['last_data_time'])
  stamp=stamp.replace(tzinfo=zone) if stamp.tzinfo is None else stamp.astimezone(zone)
  cal=calendar(market,stamp.year)
  session=cal.date_to_session(stamp.date().isoformat(),direction='previous')
  try:next_day=cal.next_session(session)
  except (ValueError,IndexError):
   cal=calendar(market,stamp.year+1);next_day=cal.next_session(session)
  # Persist comparison instants in machine-local time like the existing scanner.
  start=cal.session_open(next_day).to_pydatetime().astimezone().replace(tzinfo=None).isoformat();end=cal.session_close(next_day).to_pydatetime().astimezone().replace(tzinfo=None).isoformat()
  condition_state['target_session']={'valid_from':start,'valid_until':end}
  conn.execute('UPDATE scan_condition_states SET assessment_json=? WHERE result_id=?',(json.dumps(condition_state,ensure_ascii=False),result_id))
  if release_blocked:
   conn.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_until>?',(task['stock_id'],now))
   return kind
  joint=(result.get('score_card') or {}).get('joint_judgement')
  if joint is not None:
   state=condition_state['state']
   if state=='REJECT':
    conn.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_from=?',(task['stock_id'],start));return kind
   if state!='WATCH_CANDIDATE':return kind
  if joint is None and not alert_eligibility(result.get('grades',{}))['watching']:
   conn.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_from=?',(task['stock_id'],start));return kind
  old=conn.execute('SELECT valid_from,next_check_at FROM scan_focus WHERE stock_id=? AND valid_from=?',(task['stock_id'],start)).fetchone();due=old['next_check_at'] if old and old['valid_from']==start else start
  conn.execute('INSERT OR REPLACE INTO scan_focus VALUES(?,?,?,?,?,?,?)',(task['stock_id'],result_id,now,start,end,due,'DL/PT/LK/SF宽筛选；TY/DN可待形成，不是开仓资格'))
 elif kind=='focus':
  if release_blocked:
   conn.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_until>?',(task['stock_id'],now))
   return kind
  from web.services.runtime_settings import integer
  rows=conn.execute('SELECT valid_from,valid_until FROM scan_focus WHERE stock_id=? AND valid_from<=? AND valid_until>?',(task['stock_id'],now,now)).fetchall()
  for row in rows:
   due=next_focus_tick(row['valid_from'],now,integer(conn,'focus_scan_interval_minutes'))
   # The close boundary is an expiry marker, never an executable catch-up slot.
   due=min(due,row['valid_until'])
   conn.execute('UPDATE scan_focus SET next_check_at=? WHERE stock_id=? AND valid_from=?',(due,task['stock_id'],row['valid_from']))
 return kind

def failure(conn,task,error):
 if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='scan_run_layers'").fetchone():return 'legacy'
 layer=conn.execute('SELECT layer,day FROM scan_run_layers WHERE run_id=?',(task.get('scan_run_id'),)).fetchone()
 if not layer:return
 from web.services.scan_conditions import save_failure
 save_failure(conn,task,layer['layer'],error,datetime.now().isoformat())
 if research_task(conn,task):return 'research'
 from web.services.security_status import blocked
 if blocked(conn,task['stock_id']):
  if layer['layer']=='daily':conn.execute("UPDATE scan_daily_targets SET state='suspended',retry_at=NULL,error='已证实连续停牌' WHERE day=? AND stock_id=? AND state!='completed'",(layer['day'],task['stock_id']))
  return 'suspended'
 if layer['layer'] in ('daily','attention'):
  row=conn.execute('SELECT failures FROM scan_daily_targets WHERE day=? AND stock_id=?',(layer['day'],task['stock_id'])).fetchone()
  failures=(row[0] if row else 0)+1
  from web.services.runtime_settings import integer
  maximum=integer(conn,'scan_daily_max_attempts')
  from web.services.premarket_schedule import STALE_WINDOW
  if failures>=maximum:
   retry=None
   error=str(error)+'；已达到当日自动失败尝试上限，可手动重新准备或等待新一日批次'
  elif layer['layer']=='attention' and STALE_WINDOW in str(error):
   retry=conn.execute('SELECT next_scan_at FROM stocks WHERE id=?',(task['stock_id'],)).fetchone()[0]
  else:
   retry=(datetime.now()+timedelta(minutes=min(60,2**min(failures,6)))).isoformat()
  conn.execute("UPDATE scan_daily_targets SET state='failed',retry_at=?,error=?,failures=? WHERE day=? AND stock_id=?",(retry,str(error)[:1000],failures,layer['day'],task['stock_id']))
 else:
  retry=conn.execute('SELECT next_scan_at FROM stocks WHERE id=?',(task['stock_id'],)).fetchone()[0]
  conn.execute('UPDATE scan_focus SET next_check_at=? WHERE stock_id=? AND valid_from<=? AND valid_until>?',(retry,task['stock_id'],datetime.now().isoformat(),datetime.now().isoformat()))

def _sweep():
 from web.services.runtime_settings import integer
 from web.services.scanner import submit_scan,paused
 now=datetime.now()
 with get_db() as c:
  if paused(c):return {'paused':True}
  from web.services.premarket_schedule import refresh,capacity
  refresh(c,now);planning=capacity(c,now)
  day=now.date().isoformat()
  # Only due members enter today's ledger; no daily all-universe/focus bypass.
  rows=c.execute("SELECT id FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL AND (next_scan_at IS NULL OR next_scan_at<=?)",(now.isoformat(),)).fetchall()
  c.execute('INSERT OR IGNORE INTO scan_daily_batches VALUES(?,?,?)',(day,now.isoformat(),len(rows)))
  c.executemany('INSERT OR IGNORE INTO scan_daily_targets(day,stock_id) VALUES(?,?)',[(day,r[0]) for r in rows])
  c.execute('UPDATE scan_daily_batches SET total=(SELECT COUNT(*) FROM scan_daily_targets WHERE day=?) WHERE day=?',(day,day))
 # The dispatcher excludes suspended securities. Reconcile the ledger too,
 # rather than leaving those same rows displayed as forever unprocessed.
 daily_pending(day)
 daily=submit_scan(automatic=True,layer='attention',day=day,source='scheduled')
 return {'daily':daily,'focus':{'submitted':0},'schedule':'attention-v4','premarket':planning}

def sweep():
 """Persist checks, including zero candidates and failures, independently of runs."""
 started=datetime.now().isoformat();clock=time.monotonic();result=None;error=None;state='checked'
 try:
  result=_sweep();return result
 except BaseException as exc:
  error=(type(exc).__name__+': '+str(exc))[:1000]
  state='error' if isinstance(exc,Exception) else 'cancelled'
  raise
 finally:
  finished=datetime.now().isoformat()
  try:
   with get_db() as c:
    c.execute('INSERT INTO scan_sweep_history VALUES(?,?,?,?,?,?,?)',
     (str(uuid.uuid4()),started,finished,int((time.monotonic()-clock)*1000),
      'paused' if isinstance(result,dict) and result.get('paused') else state,
      json.dumps(result,ensure_ascii=False) if result is not None else None,error))
    # Bounded rolling history: approximately seven days at one-minute polling.
    c.execute('DELETE FROM scan_sweep_history WHERE rowid NOT IN (SELECT rowid FROM scan_sweep_history ORDER BY rowid DESC LIMIT 10080)')
  except Exception:
   # Observability failure must not turn submitted work into a failed/retried
   # sweep, or replace an original exception/cancellation.
   logger.exception('扫描检查记录写入失败；保留原扫描结果或异常，started_at=%s state=%s',started,state)
