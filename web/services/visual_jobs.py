"""Persistent second-stage work. Data tasks never wait for model admission."""
import hashlib,json,logging,os,subprocess,threading,uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path
from web.database import get_db

logger=logging.getLogger(__name__)
_thread=None
_lock=threading.Lock()
_stopping=threading.Event()
WAITING=('pending','busy','refresh_required')

def migrate(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS visual_jobs(
 id TEXT PRIMARY KEY,scope TEXT NOT NULL,stock_id TEXT NOT NULL,parent_task_id TEXT NOT NULL,
 result_id TEXT NOT NULL,run_id TEXT,stage TEXT NOT NULL,state TEXT NOT NULL,
 planned_at TEXT NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT NOT NULL,
 created_at TEXT NOT NULL,updated_at TEXT NOT NULL,retry_at TEXT,
 artifact TEXT NOT NULL,owner_pid INTEGER,claim_token TEXT,request_id TEXT,attempt_sha TEXT,
 completed_at TEXT,result_json TEXT,reason TEXT,remote_state TEXT);
 CREATE INDEX IF NOT EXISTS visual_jobs_state ON visual_jobs(state,retry_at);
 CREATE TABLE IF NOT EXISTS visual_job_events(id TEXT PRIMARY KEY,job_id TEXT NOT NULL,
 created_at TEXT NOT NULL,state TEXT NOT NULL,reason TEXT);
 CREATE TABLE IF NOT EXISTS visual_dispatch_meta(key TEXT PRIMARY KEY,value INTEGER NOT NULL);''')
 fields={r[1] for r in c.execute('PRAGMA table_info(visual_jobs)')}
 for name,kind in [('owner_birth','TEXT'),('refresh_task_id','TEXT'),('refresh_failures','INTEGER NOT NULL DEFAULT 0')]:
  if name not in fields:c.execute('ALTER TABLE visual_jobs ADD COLUMN '+name+' '+kind)
 fields={r[1] for r in c.execute('PRAGMA table_info(scan_results)')}
 for name in ('parent_task_id','data_result_id','visual_job_id','request_id','attempt_sha'):
  if name not in fields:c.execute('ALTER TABLE scan_results ADD COLUMN '+name+' TEXT')
 c.execute('CREATE UNIQUE INDEX IF NOT EXISTS scan_results_visual_request ON scan_results(visual_job_id,request_id) WHERE visual_job_id IS NOT NULL')

def event(c,job,state,reason=None,now=None):
 c.execute('INSERT INTO visual_job_events VALUES(?,?,?,?,?)',(uuid.uuid4().hex,job,now or datetime.now().isoformat(),state,reason))

def enqueue(c,task,result_id,result,now):
 from web.services.two_layer_scan import research_task
 if research_task(c,task):return
 joint=result['score_card']['joint_judgement'];context=result['score_card']['scan_task_context']
 layer=c.execute('SELECT layer FROM scan_run_layers WHERE run_id=?',(task['scan_run_id'],)).fetchone()[0]
 assessment=json.loads(c.execute('SELECT assessment_json FROM scan_condition_states WHERE task_id=?',(task['id'],)).fetchone()[0])
 if layer=='daily':
  target=assessment['target_session'];start=now;end=target['valid_until'];session=target['valid_from']
 else:
  row=c.execute('SELECT * FROM scan_focus WHERE stock_id=? AND valid_from<=? AND valid_until>? ORDER BY valid_from DESC LIMIT 1',(task['stock_id'],now,now)).fetchone()
  if not row:return
  start=row['valid_from'];end=row['valid_until'];session=start
 scope=json.dumps([task['stock_id'],layer,session,*[context[k] for k in ('mode','direction','branch','profile','rule_version')]],separators=(',',':'))
 # Only never-sent waiting slots may be replaced. Active/unknown work is immutable.
 old=c.execute("SELECT id FROM visual_jobs WHERE scope=? AND state IN ('pending','busy','refresh_required','refreshing')",(scope,)).fetchall()
 for row in old:
  c.execute("UPDATE visual_jobs SET state='superseded',updated_at=?,reason='被更新的未发送输入替代' WHERE id=?",(now,row['id']))
  event(c,row['id'],'superseded','保留旧槽覆盖；未计作模型已复核',now)
 job=uuid.uuid4().hex
 c.execute('''INSERT INTO visual_jobs(id,scope,stock_id,parent_task_id,result_id,run_id,stage,state,
 planned_at,valid_from,valid_until,created_at,updated_at,artifact) VALUES(?,?,?,?,?,?,?,'pending',?,?,?,?,?,?)''',
 (job,scope,task['stock_id'],task['id'],result_id,task['scan_run_id'],layer,task['created_at'],start,end,now,now,joint['artifact_directory']))
 event(c,job,'pending','数据已完成，视觉待复核；不代表机会资格',now)

def alive(pid):
 try:os.kill(pid,0);return True
 except ProcessLookupError:return False
 except PermissionError:return True

def process_birth(pid):
 if not pid or pid<=0:return None
 try:
  value=subprocess.run(['ps','-p',str(pid),'-o','lstart='],capture_output=True,text=True,timeout=2,env={**os.environ,'LC_ALL':'C'})
  return value.stdout.strip() if value.returncode==0 else None
 except (OSError,subprocess.TimeoutExpired):return None

def recover(c):
 for job in c.execute("SELECT * FROM visual_jobs WHERE state IN ('claimed','requesting','refreshing')").fetchall():
  if job['owner_birth'] and process_birth(job['owner_pid'])==job['owner_birth']:continue
  if job['state']=='refreshing' and job['refresh_task_id']:continue
  state='pending' if job['state']=='claimed' else ('refresh_required' if job['state']=='refreshing' else 'unknown_remote')
  c.execute('UPDATE visual_jobs SET state=?,updated_at=?,reason=? WHERE id=?',(state,datetime.now().isoformat(),'进程中断；未发送可恢复，已发送必须核对远端完成',job['id']))
  event(c,job['id'],state,'重启恢复，保留精确请求身份')

def freshness(c,job,now):
 from web.services.runtime_settings import integer
 from web.services.market_clock import market_open,validate_analysis_time
 row=c.execute('SELECT result_json FROM scan_results WHERE id=?',(job['result_id'],)).fetchone()
 if not row:return 'failed','冻结数据不存在'
 result=json.loads(row[0]);meta=result['score_card'].get('market_data_provenance',{})
 try:
  clock=now.astimezone(timezone.utc)
  validate_analysis_time(result['market'],result['last_data_time'],clock,include_hk_auction=meta.get('includes_closing_auction',False))
  stamp=meta.get('source_receipt',{}).get('snapshot_observed_at') or meta.get('fetched_at')
  observed=datetime.fromisoformat(stamp)
  if observed.tzinfo is None:return 'refresh_required','来源观察时间缺少时区'
  ttl=integer(c,'visual_live_source_ttl_seconds' if market_open(result['market'],clock) else 'visual_closed_source_ttl_seconds')
  age=(clock-observed).total_seconds()
  if age<0 or age>ttl:return 'refresh_required','输入观察时间超出工程有效期；需准备新输入'
 except (ValueError,TypeError,KeyError) as exc:return 'refresh_required',str(exc)
 return None,None

def claim(now=None):
 now=now or datetime.now();stamp=now.isoformat()
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE');recover(c)
  if c.execute("SELECT 1 FROM visual_jobs WHERE state IN ('claimed','requesting','unknown_remote') LIMIT 1").fetchone():return None
  streak=c.execute("SELECT value FROM visual_dispatch_meta WHERE key='focus_streak'").fetchone();prefer='daily' if streak and streak[0]>=2 else 'focus'
  rows=c.execute("SELECT j.*,s.monitoring_state FROM visual_jobs j JOIN stocks s ON s.id=j.stock_id WHERE j.state IN ('pending','busy') AND (j.retry_at IS NULL OR j.retry_at<=?) ORDER BY (j.stage!=?),j.planned_at,j.rowid",(stamp,prefer)).fetchall()
  for r in rows:
   job=dict(r)
   from web.services.two_layer_scan import research_task
   parent=c.execute('SELECT scan_run_id FROM analysis_tasks WHERE id=?',(job['parent_task_id'],)).fetchone()
   if parent and research_task(c,dict(parent)):
    c.execute("UPDATE visual_jobs SET state='history_only',updated_at=?,reason='研究用途不进入正常视觉调度' WHERE id=?",(stamp,job['id']))
    event(c,job['id'],'history_only','保留旧研究视觉任务，不提交正常模型请求',stamp)
    continue
   if job['planned_at']>stamp:continue
   if job['monitoring_state']!='enabled' or stamp>=job['valid_until']:
    c.execute("UPDATE visual_jobs SET state='expired',updated_at=?,reason='目标时段结束或品种停用' WHERE id=?",(stamp,job['id']));event(c,job['id'],'expired');continue
   if stamp<job['valid_from']:continue
   state,reason=freshness(c,job,now)
   if state:
    c.execute('UPDATE visual_jobs SET state=?,updated_at=?,reason=? WHERE id=?',(state,stamp,reason,job['id']));event(c,job['id'],state,reason);continue
   token=uuid.uuid4().hex;request=uuid.uuid4().hex
   birth=process_birth(os.getpid())
   if birth is None:raise RuntimeError('无法确认进程出生身份，未领取模型任务')
   c.execute("UPDATE visual_jobs SET state='claimed',owner_pid=?,owner_birth=?,claim_token=?,request_id=?,updated_at=? WHERE id=?",(os.getpid(),birth,token,request,stamp,job['id']))
   value=(streak[0] if streak else 0)+1 if job['stage']=='focus' else 0
   c.execute("INSERT OR REPLACE INTO visual_dispatch_meta VALUES('focus_streak',?)",(value,))
   event(c,job['id'],'claimed','已领取，尚未向模型发送',stamp)
   return {**job,'state':'claimed','claim_token':token,'request_id':request}

def begin(job,attempt_sha):
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE')
  updated=c.execute("UPDATE visual_jobs SET state='requesting',attempt_sha=?,updated_at=? WHERE id=? AND claim_token=? AND request_id=? AND state='claimed'",(attempt_sha,datetime.now().isoformat(),job['id'],job['claim_token'],job['request_id'])).rowcount
  if updated:event(c,job['id'],'requesting','写入发送意图，随后由原共享 gate 准入')
  return bool(updated)

def finish(job,remote_state,result=None,error=None,now=None):
 now=now or datetime.now();stamp=now.isoformat()
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute("SELECT * FROM visual_jobs WHERE id=? AND claim_token=? AND request_id=? AND state IN ('requesting','unknown_remote')",(job['id'],job['claim_token'],job['request_id'])).fetchone()
  if not row:return False
  if result is not None:
   binding=result['score_card']['joint_judgement']['input_binding']
   if any(binding.get(k)!=v for k,v in {'task_id':row['parent_task_id'],'request_id':row['request_id'],'input_sha256':row['attempt_sha']}.items()):raise ValueError('视觉完成与精确请求身份不匹配')
  if remote_state not in ('server_finished','http_error_response','not_submitted'):
   state='unknown_remote';reason='远端完成未知，不能自动释放或重放'
  elif remote_state=='not_submitted':state='busy';reason=error or '模型忙，暂缓；尚未发送'
  elif result is None or error or remote_state=='http_error_response':state='failed';reason=error or '视觉复核失败'
  else:
   state,reason=freshness(c,dict(row),now)
   if state:state='expired'
   elif stamp>=row['valid_until']:state='expired';reason='模型完成时目标时段已结束'
   else:
    state='completed';reason=error
    current=c.execute('SELECT analysis_task_id,monitoring_state FROM stocks WHERE id=?',(row['stock_id'],)).fetchone()
    parent=c.execute('SELECT * FROM analysis_tasks WHERE id=?',(row['parent_task_id'],)).fetchone()
    from web.services.two_layer_scan import research_task
    if parent and research_task(c,dict(parent)):
     from web import config
     from web.services.opportunities import record_result
     task=dict(parent)
     task['visual_identity']={k:row[k] for k in ('id','request_id','attempt_sha','result_id','parent_task_id')}
     record_result(c,task,result,config.CHARTS_DIR,stamp,visual_review=True)
     state='history_only';reason='研究复核仅保存证据，不更新正常品种及关注池'
    elif current and current['analysis_task_id']==row['parent_task_id'] and current['monitoring_state']=='enabled':
     from web import config
     from web.services.opportunities import record_result
     task=dict(c.execute('SELECT * FROM analysis_tasks WHERE id=?',(row['parent_task_id'],)).fetchone())
     task['visual_identity']={k:row[k] for k in ('id','request_id','attempt_sha','result_id','parent_task_id')}
     # record_result rechecks the real analysis clock; live outbox also rechecks
     # validate_data_time when delivering. Visual completion cannot move focus due.
     record_result(c,task,result,config.CHARTS_DIR,stamp,visual_review=True)
     c.execute('UPDATE stocks SET score_card_json=? WHERE id=? AND analysis_task_id=?',(json.dumps(result['score_card'],ensure_ascii=False),row['stock_id'],row['parent_task_id']))
    else:state='history_only';reason='已有更新输入或品种停用；仅历史复核，未发布当前结果'
  retry=(now+timedelta(minutes=1)).isoformat() if state=='busy' else None
  c.execute('UPDATE visual_jobs SET state=?,reason=?,remote_state=?,result_json=?,updated_at=?,completed_at=?,retry_at=? WHERE id=?',(state,reason,remote_state,json.dumps(result,ensure_ascii=False) if result else None,stamp,stamp if state in ('completed','history_only','failed','expired') else None,retry,row['id']))
  event(c,row['id'],state,reason,stamp);return True

def bound_remote_receipt(job,attempt):
 """An exact attempt's saved terminal receipt, never generic idle telemetry."""
 from web.services.scan_joint_m29.contract import sha
 try:
  public=json.loads((attempt/'input.json').read_text())
  request=json.loads((attempt/'request.json').read_text())
  manifest=json.loads((attempt/'request_manifest.json').read_text())
  summary=json.loads((attempt/'remote-completion.json').read_text())
  with get_db() as c:row=c.execute('SELECT attempt_sha FROM visual_jobs WHERE id=? AND claim_token=? AND request_id=?',(job['id'],job['claim_token'],job['request_id'])).fetchone()
  if not row or public['request_id']!=job['request_id'] or public['task_id']!=job['parent_task_id'] or public['input_sha256']!=row[0] or sha({k:v for k,v in public.items() if k!='input_sha256'})!=row[0]:return 'unknown_remote_completion'
  if manifest['request_sha256']!=sha(request) or manifest['input_sha256']!=row[0]:return 'unknown_remote_completion'
  identity_path=attempt/'request_identity.json'
  if identity_path.exists():
   identity=json.loads(identity_path.read_text())
   if any(identity.get(k)!=v for k,v in {'request_id':job['request_id'],'task_id':job['parent_task_id'],'input_sha256':row[0],'request_sha256':sha(request)}.items()):return 'unknown_remote_completion'
  elif summary.get('model_called') is not False or summary.get('remote_completion_state')!='not_submitted':return 'unknown_remote_completion'
  state=summary.get('remote_completion_state')
  if state=='server_finished' and summary.get('finish_reason') not in ('stop','length','content_filter'):return 'unknown_remote_completion'
  return state if state in ('server_finished','http_error_response','not_submitted') else 'unknown_remote_completion'
 except (OSError,ValueError,KeyError,TypeError):return 'unknown_remote_completion'

def run_one(job,review=None):
 from web import config
 from web.services.scan_joint_m29.contract import sha
 from web.services.vision_backend import review_frozen,settings
 from web.services.scan_evidence import write_json
 remote='unknown_remote_completion';result=None;error=None;attempt=None
 try:
  cfg=settings()
  if cfg.get('scan_model_enabled')!='1' or _stopping.is_set():
   with get_db() as c:c.execute("UPDATE visual_jobs SET state='pending',updated_at=? WHERE id=? AND claim_token=? AND request_id=? AND state='claimed'",(datetime.now().isoformat(),job['id'],job['claim_token'],job['request_id']))
   return
  source=Path(job['artifact']);public=json.loads((source/'input.json').read_text());png=(source/'input.png').read_bytes()
  if sha({k:v for k,v in public.items() if k!='input_sha256'})!=public['input_sha256'] or hashlib.sha256(png).hexdigest()!=public['image_sha256']:raise ValueError('冻结输入被修改')
  public['request_id']=job['request_id'];public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
  attempt=config.CHARTS_DIR/'visual_attempts'/job['request_id'];attempt.mkdir(parents=True,exist_ok=False)
  write_json(attempt/'input.json',public);(attempt/'input.png').write_bytes(png)
  with get_db() as c:original=json.loads(c.execute('SELECT result_json FROM scan_results WHERE id=?',(job['result_id'],)).fetchone()[0])
  if not begin(job,public['input_sha256']):return
  result=(review or review_frozen)(original,public,attempt,png,cfg)
  remote=bound_remote_receipt(job,attempt)
  error=next((i['code'] for i in result['score_card']['joint_judgement'].get('issues',[]) if i.get('owner')=='runtime'),None)
 except Exception as exc:
  error=str(exc)
  # A proven pre-send failure can release only its claimed identity.
  with get_db() as c:
   r=c.execute('SELECT state FROM visual_jobs WHERE id=? AND claim_token=? AND request_id=?',(job['id'],job['claim_token'],job['request_id'])).fetchone()
   if r and r[0]=='claimed':
    c.execute("UPDATE visual_jobs SET state='failed',reason=?,updated_at=? WHERE id=? AND claim_token=? AND request_id=?",(error,datetime.now().isoformat(),job['id'],job['claim_token'],job['request_id']));event(c,job['id'],'failed',error);return
  if attempt is not None:remote=bound_remote_receipt(job,attempt)
  logger.exception('视觉复核失败 job=%s',job['id'])
 finish(job,remote,result,error)

def refresh_waiting():
 from web.services.analysis_tasks import get_task_manager,TaskConflict,QueueFull
 now=datetime.now().isoformat()
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE');recover(c)
  for r in c.execute("SELECT * FROM visual_jobs WHERE state='refreshing' AND refresh_task_id IS NOT NULL").fetchall():
   task=c.execute('SELECT state,error_message FROM analysis_tasks WHERE id=?',(r['refresh_task_id'],)).fetchone()
   if task and task['state'] in ('queued','running'):continue
   if task and task['state']=='completed':
    c.execute("UPDATE visual_jobs SET state='superseded',reason='精确刷新任务已产生新输入',updated_at=? WHERE id=?",(now,r['id']));event(c,r['id'],'superseded');continue
   failures=r['refresh_failures']+1;retry=(datetime.now()+timedelta(minutes=min(60,2**min(failures,6)))).isoformat()
   c.execute("UPDATE visual_jobs SET state='refresh_required',refresh_task_id=NULL,refresh_failures=?,retry_at=?,reason=? WHERE id=?",(failures,retry,'刷新任务失败或中断，保留未知状态并退避',r['id']));event(c,r['id'],'refresh_required','刷新失败，等待退避')
  rows=[dict(r) for r in c.execute("SELECT * FROM visual_jobs WHERE state='refresh_required' AND (retry_at IS NULL OR retry_at<=?)",(now,))]
 for job in rows:
  if now>=job['valid_until']:
   with get_db() as c:c.execute("UPDATE visual_jobs SET state='expired',reason='目标时段已结束' WHERE id=? AND state='refresh_required'",(job['id'],))
   continue
  token=uuid.uuid4().hex
  with get_db() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute("UPDATE visual_jobs SET state='refreshing',owner_pid=?,owner_birth=?,claim_token=?,refresh_task_id=NULL WHERE id=? AND state='refresh_required'",(os.getpid(),process_birth(os.getpid()),token,job['id'])).rowcount:continue
  try:submitted=get_task_manager().submit([job['stock_id']],purpose='scan',scan_run_id=job['run_id'])
  except (TaskConflict,QueueFull,LookupError) as exc:
   with get_db() as c:c.execute("UPDATE visual_jobs SET state='refresh_required',reason=?,retry_at=? WHERE id=? AND state='refreshing' AND claim_token=?",(str(exc),(datetime.now()+timedelta(minutes=1)).isoformat(),job['id'],token))
   continue
  except Exception:
   with get_db() as c:c.execute("UPDATE visual_jobs SET state='refresh_required',reason='刷新提交失败',retry_at=? WHERE id=? AND state='refreshing' AND claim_token=?",((datetime.now()+timedelta(minutes=2)).isoformat(),job['id'],token))
   logger.exception('刷新提交失败 job=%s',job['id']);continue
  with get_db() as c:
   c.execute("UPDATE visual_jobs SET refresh_task_id=?,updated_at=? WHERE id=? AND state='refreshing' AND claim_token=?",(submitted['task_ids'][0],now,job['id'],token));event(c,job['id'],'refreshing','等待精确数据刷新任务 '+submitted['task_ids'][0])

def sweep():
 global _thread
 from web.services.vision_backend import settings
 from web.services.scanner import paused
 with get_db() as c:
  c.execute('BEGIN IMMEDIATE');recover(c)
  if paused(c):return {'paused':True}
 if settings().get('scan_model_enabled')!='1':return {'model_disabled':True}
 with _lock:
  if _thread and _thread.is_alive():return {'running':True}
  refresh_waiting();job=claim()
  if not job:return {'submitted':0}
  _stopping.clear();_thread=threading.Thread(target=run_one,args=(job,),name='zq-visual',daemon=True);_thread.start()
  return {'submitted':1,'job_id':job['id']}

def status(c):
 counts={r[0]:r[1] for r in c.execute('SELECT state,count(*) FROM visual_jobs GROUP BY state')}
 jobs=[dict(r) for r in c.execute('SELECT j.id,j.stock_id,j.result_id,j.parent_task_id,j.stage,j.state,j.planned_at,j.created_at,j.updated_at,j.completed_at,j.reason,j.request_id,s.symbol FROM visual_jobs j JOIN stocks s ON s.id=j.stock_id ORDER BY j.rowid DESC LIMIT 20')]
 events=[dict(r) for r in c.execute('SELECT * FROM visual_job_events ORDER BY rowid DESC LIMIT 20')]
 current={r[0]:r[1] for r in c.execute("SELECT j.state,count(*) FROM visual_jobs j JOIN stocks s ON s.id=j.stock_id WHERE s.monitoring_state='enabled' AND s.analysis_task_id=j.parent_task_id AND j.valid_until>? GROUP BY j.state",(datetime.now().isoformat(),))}
 return {'counts':counts,'current_counts':current,'jobs':jobs,'events':events,'data_completed_is_not_visual_completed':True,'notification_eligible':False}

def shutdown():
 _stopping.set()
 with get_db() as c:
  for job in c.execute("SELECT * FROM visual_jobs WHERE owner_pid=? AND state IN ('claimed','requesting')",(os.getpid(),)).fetchall():
   state='pending' if job['state']=='claimed' else 'unknown_remote'
   c.execute('UPDATE visual_jobs SET state=?,reason=? WHERE id=? AND claim_token=? AND request_id=?',(state,'服务停止，已发送请求仍须精确远端回执',job['id'],job['claim_token'],job['request_id']))
   event(c,job['id'],state,'服务停止，未自动取消远端推理')
