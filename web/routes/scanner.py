"""Product APIs for instruments, scan coverage and actionable opportunities."""
import json
import re
import uuid
from datetime import datetime
from typing import Literal
from pathlib import Path
from fastapi import APIRouter,HTTPException,Query
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field,field_validator
from web import config
from web.database import get_db
from web.services.scanner import submit_scan,paused,interval_minutes
from web.services.analysis_tasks import TaskConflict,QueueFull
from web.services.opportunities import expire

router=APIRouter(prefix='/api/scanner',tags=['scanner'])

class AddInstruments(BaseModel):
    symbols:list[str]=Field(min_length=1,max_length=1000)
    preview_token:str|None=Field(default=None,max_length=100)
    state:Literal['enabled','paused']='enabled'
    tags:list[str]=Field(default_factory=list,max_length=100)
    @field_validator('tags')
    @classmethod
    def valid_tags(cls,values):
        tags=list(dict.fromkeys(v.strip() for v in values if v.strip()))
        if any(len(t)>128 for t in tags):raise ValueError('标签长度最多128个字符')
        return tags
    @field_validator('symbols')
    @classmethod
    def validate_symbols(cls,values):
        result=[]
        for value in values:
            value=value.strip().upper()
            if not re.fullmatch(r'[A-Z0-9.^-]{1,20}',value):raise ValueError(f'股票代码格式无效: {value}')
            if value.isdigit():
                if len(value)==6:pass
                elif 1<=len(value)<=5:value=value.zfill(5)
                else:raise ValueError('数字代码应为六位A股或一至五位港股')
            if value not in result:result.append(value)
        return result

class InstrumentTags(AddInstruments):
    symbols:list[str]=Field(default_factory=list)
    stock_ids:list[str]=Field(min_length=1,max_length=1000)


def assign_tags(conn,sid,tags,now):
    conn.execute('DELETE FROM stock_tags WHERE stock_id=?',(sid,))
    for tag in tags:
        conn.execute('INSERT OR IGNORE INTO tags(id,name,created_at) VALUES (?,?,?)',(str(uuid.uuid4()),tag,now))
        tid=conn.execute('SELECT id FROM tags WHERE name=?',(tag,)).fetchone()[0]
        conn.execute('INSERT OR IGNORE INTO stock_tags(stock_id,tag_id) VALUES (?,?)',(sid,tid))


class Membership(BaseModel):
    stock_ids:list[str]=Field(min_length=1,max_length=1000)
    state:Literal['enabled','paused','archived']

class ScanRequest(BaseModel):
    stock_ids:list[str]|None=None

class IndexImport(BaseModel):
    directory:str=Field(min_length=1,max_length=2000)
    mapping_directory:str|None=None

@router.get('/index-universe')
def index_universe():
    from web.services.index_universe import status
    with get_db() as conn:return status(conn)

@router.post('/index-universe/preview')
def preview_index_universe(req:IndexImport):
    from web.services.index_universe import preview
    try:return preview(req.directory,req.mapping_directory)
    except (ValueError,KeyError,TypeError,OSError) as exc:raise HTTPException(400,'来源资料校验失败：'+str(exc))

@router.post('/index-universe/import')
def import_index_universe(req:IndexImport):
    from web.services.index_universe import import_snapshot
    try:return import_snapshot(req.directory,req.mapping_directory)
    except (ValueError,KeyError,TypeError,OSError) as exc:raise HTTPException(400,'来源资料校验失败：'+str(exc))

@router.get('/proxy-universe')
def proxy_universe_status():
    from web.services.proxy_universe import status
    with get_db() as c:return status(c)

@router.post('/proxy-universe/preview')
def proxy_universe_preview(req:IndexImport):
    from web.services.proxy_universe import preview
    try:return preview(req.directory)
    except (ValueError,KeyError,TypeError,OSError,StopIteration) as exc:raise HTTPException(400,'代理资料校验失败：'+str(exc))

@router.post('/proxy-universe/import')
def proxy_universe_import(req:IndexImport):
    from web.services.proxy_universe import import_snapshot
    try:return import_snapshot(req.directory)
    except (ValueError,KeyError,TypeError,OSError,StopIteration) as exc:raise HTTPException(400,'代理资料校验失败：'+str(exc))

@router.post('/proxy-universe/revoke')
def proxy_universe_revoke():
    from web.services.proxy_universe import revoke
    return revoke()

class ScanConfig(BaseModel):
    interval_minutes:int=Field(ge=5,le=1440)
    paused:bool=False

class Review(BaseModel):
    state:Literal['new','viewed','ignored']

@router.get('/instruments')
def instruments(state:str='',search:str='',tag:str='',errors:bool=False,index_code:str='',market:str='',opportunity:str='',page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100)):
    if state not in ('','current','enabled','paused','archived'):raise HTTPException(422,'品种状态无效')
    if market not in ('','cn','hk','us'):raise HTTPException(422,'市场无效')
    where='end_date IS NULL AND is_gt_sample=0 AND monitoring_state IS NOT NULL';params=[]
    if market:where+=' AND market=?';params.append(market)
    if state=='current':where+=" AND monitoring_state!='archived'"
    elif state:where+=' AND monitoring_state=?';params.append(state)
    if errors:where+=" AND (EXISTS (SELECT 1 FROM scan_daily_targets d WHERE d.stock_id=stocks.id AND d.day=(SELECT MAX(day) FROM scan_daily_batches) AND d.state='failed') OR (scan_error IS NOT NULL AND NOT EXISTS (SELECT 1 FROM scan_daily_targets d WHERE d.stock_id=stocks.id AND d.day=(SELECT MAX(day) FROM scan_daily_batches))))"
    if opportunity not in ('','soon','week','fortnight','other'):raise HTTPException(422,'机会判断无效')
    if opportunity:
        where+=' AND opportunity_horizon=?';params.append(opportunity)
    from web.services.index_universe import INDEXES,current_id,sources
    from web.services.proxy_universe import ID as proxy_id,sources as proxy_sources
    if index_code and index_code not in INDEXES and index_code!=proxy_id:raise HTTPException(422,'指数来源无效')
    if search:where+=' AND (symbol LIKE ? OR symbol_name LIKE ?)';params.extend([f'%{search}%',f'%{search}%'])
    with get_db() as conn:
        if tag:
            where+=' AND id IN (SELECT st.stock_id FROM stock_tags st JOIN tags t ON t.id=st.tag_id WHERE t.name=?)';params.append(tag)
        if index_code==proxy_id:
            where+=' AND id IN (SELECT p.stock_id FROM universe_proxy_memberships p JOIN universe_proxy_imports i ON i.universe_id=p.universe_id WHERE i.active=1 AND p.universe_id=?)';params.append(proxy_id)
        elif index_code:
            where+=' AND id IN (SELECT stock_id FROM universe_index_memberships WHERE import_id=? AND index_code=?)'
            params.extend([current_id(conn) or '',index_code])
        total=conn.execute('SELECT COUNT(*) FROM stocks WHERE '+where,params).fetchone()[0]
        items=conn.execute('SELECT id,symbol,symbol_name,market,opportunity_horizon,opportunity_reason,scan_window_start_at,scan_deadline_at,monitoring_state,scan_classification,status,analysis_task_id,last_scan_success_at,next_scan_at,scan_error,scan_failures,error_message,kline_end_time,dl_grade,pt_grade,lk_grade,sf_grade,ty_grade,dn_grade,chart_path,score_card_json FROM stocks WHERE '+where+' ORDER BY created_at DESC,id LIMIT ? OFFSET ?',params+[page_size,(page-1)*page_size]).fetchall()
        output=[]
        index_sources=sources(conn,[r['id'] for r in items])
        for sid,proofs in proxy_sources(conn,[r['id'] for r in items]).items():index_sources.setdefault(sid,[]).extend(proofs)
        from scheduler.engine import get_scheduler
        scheduler=get_scheduler()
        scheduler_running=bool(scheduler and scheduler.running)
        now=datetime.now().isoformat()
        for r in items:
            stock=dict(r)
            stock['scheduler_running']=scheduler_running
            finished=conn.execute("SELECT MAX(finished_at) FROM analysis_tasks WHERE stock_id=? AND state IN ('completed','failed')",(stock['id'],)).fetchone()[0]
            stock['last_scan_finished_at']=max(filter(None,[finished,stock.get('last_scan_success_at')]),default=None)
            daily=conn.execute("SELECT state,error,failures FROM scan_daily_targets WHERE stock_id=? AND day=(SELECT MAX(day) FROM scan_daily_batches)",(stock['id'],)).fetchone()
            if daily:
                stock['scan_error']=daily['error'] if daily['state']=='failed' else None
                stock['scan_failures']=daily['failures']
                stock['daily_scan_state']=daily['state']
            try:card=json.loads(stock.get('score_card_json') or '{}')
            except (ValueError,TypeError):card={}
            stock['assessment_state']=(card.get('joint_judgement') or {}).get('decision')
            stock['evaluation_stage']=(card.get('scan_task_context') or {}).get('evaluation_stage')
            focus=conn.execute('SELECT next_check_at FROM scan_focus WHERE stock_id=? AND valid_from<=? AND valid_until>? ORDER BY valid_from DESC LIMIT 1',(stock['id'],now,now)).fetchone()
            stock['next_focus_check_at']=focus[0] if focus and scheduler_running else None
            stock['scan_schedule_label']='调度未开启' if not scheduler_running else '按机会分层扫描'
            from web.services.security_status import state as security_state
            stock['security_status']=security_state(conn,stock['id'])
            if stock['security_status'] and stock['security_status']['status'] in ('suspended','evidence_unverified'):
                stock['scan_schedule_label']='停牌期间停止扫描'
                stock['next_focus_check_at']=None
            stock['index_sources']=index_sources.get(stock['id'],[])
            from web.services.source_tags import ids_for_stock
            stock['source_tag_ids']=ids_for_stock(conn,stock['id'])
            stock['source_tags']=[r[0] for r in conn.execute('SELECT t.name FROM tags t JOIN stock_tags st ON st.tag_id=t.id JOIN universe_source_tags u ON u.tag_id=t.id WHERE st.stock_id=?',(stock['id'],))]
            stock['can_annotate']=bool(stock.pop('chart_path') and stock.pop('score_card_json',None) and stock['kline_end_time'])
            stock.pop('score_card_json',None)
            stock['tags']=[t[0] for t in conn.execute('SELECT t.name FROM stock_tags st JOIN tags t ON t.id=st.tag_id WHERE st.stock_id=? ORDER BY t.name',(r['id'],))]
            output.append(stock)
    return {'items':output,'scheduler_running':scheduler_running,'total':total,'page':page,'total_pages':max(1,(total+page_size-1)//page_size)}

@router.post('/instruments/{sid}/annotation')
def instrument_annotation(sid:str):
    """Freeze the last successful analysis without fabricating human GT."""
    from web.routes.labels import _get_or_create_snapshot, snapshot_cutoff
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        source=conn.execute('SELECT * FROM stocks WHERE id=? AND end_date IS NULL AND is_gt_sample=0 AND monitoring_state IS NOT NULL',(sid,)).fetchone()
        if not source:raise HTTPException(404,'品种不存在')
        if not source['kline_end_time'] or not source['score_card_json']:
            raise HTTPException(409,'请先完成分析，再加入标注')
        cutoff=snapshot_cutoff(source['market'],source['kline_end_time'])
        existing=conn.execute('SELECT id FROM stocks WHERE symbol=? AND market=? AND end_date=?',(source['symbol'],source['market'],cutoff)).fetchone()
        if existing:return {'stock_id':existing['id'],'created':False,'end_date':cutoff}
        path=Path(source['chart_path'] or '').resolve()
        if not path.is_relative_to(config.CHARTS_DIR.resolve()) or not path.is_file():
            raise HTTPException(409,'分析图表不存在，请重新分析后再加入标注')
        with path.open('rb') as image_file:
            if image_file.read(8)!=b'\x89PNG\r\n\x1a\n':raise HTTPException(409,'分析图表无效，请重新分析')
        stock_id=_get_or_create_snapshot(conn,source,cutoff,source['kline_end_time'])
        names=[r[0] for r in conn.execute('SELECT t.name FROM tags t JOIN stock_tags st ON st.tag_id=t.id WHERE st.stock_id=?',(sid,))]
        assign_tags(conn,stock_id,names,datetime.now().isoformat())
    return {'stock_id':stock_id,'created':True,'end_date':cutoff}

class InstrumentPreview(AddInstruments):
    symbols:list[str]=Field(min_length=1,max_length=50)

class InstrumentEdit(BaseModel):
    name:str=Field(min_length=1,max_length=200)
    tags:list[str]=Field(default_factory=list,max_length=100)
    @field_validator('tags')
    @classmethod
    def valid_tags(cls,values):return AddInstruments.valid_tags(values)

@router.post('/instruments/preview')
def preview_instruments(req:InstrumentPreview):
    from web.services.instrument_lookup import preview
    return preview(req.symbols)

@router.put('/instruments/{sid}/metadata')
def edit_instrument(sid:str,req:InstrumentEdit):
    name=req.name.strip()
    if not name:raise HTTPException(422,'名称不能为空')
    tags=AddInstruments.valid_tags(req.tags)
    now=datetime.now().isoformat()
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if not conn.execute('SELECT id FROM stocks WHERE id=? AND end_date IS NULL AND is_gt_sample=0 AND monitoring_state IS NOT NULL',(sid,)).fetchone():raise HTTPException(404,'品种不存在')
        conn.execute('UPDATE stocks SET symbol_name=?,updated_at=? WHERE id=?',(name,now,sid))
        conn.execute('INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES(?,?,?)',('instrument_name_override:'+sid,name,now))
        assign_tags(conn,sid,tags,now)
    return {'updated':True}

@router.post('/instruments')
def add_instruments(req:AddInstruments):
    now=datetime.now().isoformat();added=0;existing=0
    metadata={}
    if req.preview_token:
        from web.services.instrument_lookup import confirmed
        try:metadata=confirmed(req.preview_token,req.symbols)
        except ValueError as exc:raise HTTPException(409,str(exc))
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        for symbol in req.symbols:
            row=conn.execute('SELECT id,monitoring_state FROM stocks WHERE symbol=? AND end_date IS NULL AND is_gt_sample=0',(symbol,)).fetchone()
            if row and row['monitoring_state'] is not None:
                conn.execute('INSERT OR IGNORE INTO universe_manual_memberships VALUES(?,?)',(row['id'],now))
                if metadata.get(symbol,{}).get('name'):conn.execute("UPDATE stocks SET symbol_name=? WHERE id=? AND (symbol_name IS NULL OR symbol_name='')",(metadata[symbol]['name'],row['id']))
                existing+=1;continue
            market='cn' if symbol.isdigit() and len(symbol)==6 else 'hk' if symbol.isdigit() else 'us'
            stock_id=row['id'] if row else str(uuid.uuid4())
            if row:
                conn.execute('UPDATE stocks SET monitoring_state=?,next_scan_at=NULL,updated_at=? WHERE id=?',(req.state,now,row['id']))
            else:
                conn.execute("INSERT INTO stocks(id,symbol,market,monitoring_state,status,created_at,updated_at) VALUES (?,?,?,?,'pending',?,?)",(stock_id,symbol,market,req.state,now,now))
            if metadata.get(symbol,{}).get('name'):conn.execute('UPDATE stocks SET symbol_name=? WHERE id=?',(metadata[symbol]['name'],stock_id))
            if req.tags:assign_tags(conn,stock_id,req.tags,now)
            conn.execute('INSERT OR IGNORE INTO universe_manual_memberships VALUES(?,?)',(stock_id,now))
            added+=1
    return {'added':added,'existing':existing}

@router.put('/instruments/tags')
def tags(req:InstrumentTags):
    ids=list(dict.fromkeys(req.stock_ids))
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        for sid in ids:
            if not conn.execute('SELECT 1 FROM stocks WHERE id=? AND monitoring_state IS NOT NULL AND end_date IS NULL AND is_gt_sample=0',(sid,)).fetchone():
                raise HTTPException(404,'品种不存在')
            changed_at=datetime.now().isoformat()
            assign_tags(conn,sid,req.tags,changed_at)
            conn.execute('UPDATE stocks SET updated_at=? WHERE id=?',(changed_at,sid))
    return {'updated':len(ids)}


@router.put('/instruments/state')
def membership(req:Membership):
    now=datetime.now().isoformat();ids=list(dict.fromkeys(req.stock_ids));marks=','.join('?' for _ in ids)
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        found=conn.execute(f'SELECT id FROM stocks WHERE end_date IS NULL AND is_gt_sample=0 AND monitoring_state IS NOT NULL AND id IN ({marks})',ids).fetchall()
        if len(found)!=len(ids):raise HTTPException(404,'部分品种不存在')
        for sid in ids:
            if req.state!='enabled':
                from web.services.instrument_membership import deactivate
                deactivate(conn,sid,now,stop_daily=req.state=='archived')
            conn.execute('UPDATE stocks SET monitoring_state=?,next_scan_at=NULL,updated_at=? WHERE id=?',(req.state,now,sid))
            if req.state=='enabled':
                conn.execute("UPDATE scan_daily_targets SET state='pending' WHERE stock_id=? AND day=? AND state='cancelled'",(sid,now[:10]))
    return {'updated':len(ids)}

@router.post('/scan',status_code=202)
def scan(req:ScanRequest):
    # Compatibility URL for ordinary UI scans: never dispatch the legacy worker.
    from web.services.two_layer_scan import prepare_attention
    try:return prepare_attention(req.stock_ids)
    except (TaskConflict,QueueFull) as exc:raise HTTPException(409,str(exc))
    except ValueError as exc:raise HTTPException(400,str(exc))

@router.post('/daily',status_code=202)
def daily_scan(req:ScanRequest|None=None):
    from web.services.two_layer_scan import prepare_daily
    try:return prepare_daily(req.stock_ids if req else None)
    except (TaskConflict,QueueFull) as exc:raise HTTPException(409,str(exc))
    except ValueError as exc:raise HTTPException(400,str(exc))

@router.post('/focus-scan',status_code=202)
def focus_scan():
    try:return submit_scan(layer='focus')
    except (TaskConflict,QueueFull) as exc:raise HTTPException(409,str(exc))
    except ValueError as exc:raise HTTPException(400,str(exc))

@router.get('/focus')
def focus_list():
    now=datetime.now().isoformat()
    with get_db() as c:
        items=[dict(r) for r in c.execute("SELECT f.*,s.symbol,s.symbol_name,s.market,s.scan_error,s.monitoring_state FROM scan_focus f JOIN stocks s ON s.id=f.stock_id WHERE f.valid_until>? AND s.monitoring_state='enabled' ORDER BY f.valid_from,s.symbol",(now,))]
        batches=[dict(r) for r in c.execute("SELECT b.*,d.state,COUNT(*) AS count FROM scan_daily_batches b JOIN scan_daily_targets d ON d.day=b.day GROUP BY b.day,d.state ORDER BY b.day DESC LIMIT 20")]
        assessments=[]
        for row in c.execute('SELECT a.*,s.symbol FROM scan_condition_states a JOIN stocks s ON s.id=a.stock_id ORDER BY a.created_at DESC LIMIT 50'):
            assessments.append({**json.loads(row['assessment_json']),'stock_id':row['stock_id'],'symbol':row['symbol'],'created_at':row['created_at']})
        current_daily=[]
        latest_day=batches[0]['day'] if batches else None
        for row in c.execute("""SELECT a.*,s.symbol FROM scan_daily_targets d
            JOIN scan_condition_states a ON a.result_id=d.result_id
            JOIN stocks s ON s.id=d.stock_id WHERE d.day=? AND s.monitoring_state='enabled'
            AND s.end_date IS NULL AND s.is_gt_sample=0
            AND (a.stage='daily_pool' OR EXISTS (SELECT 1 FROM analysis_tasks t JOIN scan_run_layers l ON l.run_id=t.scan_run_id JOIN scan_runs r ON r.id=l.run_id WHERE t.id=a.task_id AND l.layer='attention' AND r.source!='research_manual'))
            ORDER BY s.symbol""",(latest_day,)):
            current_daily.append({**json.loads(row['assessment_json']),'stock_id':row['stock_id'],'symbol':row['symbol'],'created_at':row['created_at']})
        for item in items:
            selected=c.execute('SELECT assessment_json FROM scan_condition_states WHERE result_id=?',(item['result_id'],)).fetchone()
            latest=c.execute("""SELECT a.assessment_json FROM scan_condition_states a
                JOIN analysis_tasks t ON t.id=a.task_id JOIN scan_runs r ON r.id=t.scan_run_id
                WHERE a.stock_id=? AND a.stage='entry_review' AND a.created_at>=? AND a.created_at<?
                AND r.source!='research_manual' ORDER BY a.created_at DESC LIMIT 1""",(item['stock_id'],item['valid_from'],item['valid_until'])).fetchone()
            item['selection_assessment']=json.loads(selected[0]) if selected else None
            item['latest_assessment']=json.loads(latest[0]) if latest else None
            item['assessment_status']='recorded' if selected else 'legacy_not_recorded'
    current_ids={a['task_id'] for a in current_daily}
    return {'items':items,'daily_batches':batches,'assessments':assessments,
        'current_daily_assessments':current_daily,
        'historical_daily_assessments':[a for a in assessments if a['evaluation_stage']=='daily_pool' and a['task_id'] not in current_ids]}

@router.get('/scope')
def scan_scope():
    from web.services.scan_context import describe
    with get_db() as conn:return describe(conn)

@router.get('/results/{result_id}')
def scan_result(result_id:str):
    """Read the immutable original result referenced by a condition assessment."""
    with get_db() as c:
        row=c.execute('SELECT * FROM scan_results WHERE id=?',(result_id,)).fetchone()
        if not row:raise HTTPException(404,'扫描结果不存在')
        result=dict(row)
        result['result_json']=json.loads(result['result_json'])
    return result

@router.get('/status')
def status():
    from web.services.analysis_tasks import get_task_manager
    with get_db() as conn:
        counts={r[0]:r[1] for r in conn.execute('SELECT monitoring_state,COUNT(*) FROM stocks WHERE end_date IS NULL AND is_gt_sample=0 AND monitoring_state IS NOT NULL GROUP BY monitoring_state')}
        coverage=conn.execute("SELECT COUNT(*),SUM(last_scan_success_at IS NOT NULL),SUM(scan_error IS NOT NULL) FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL AND is_gt_sample=0").fetchone()
        due=conn.execute("SELECT COUNT(*) FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL AND is_gt_sample=0 AND (next_scan_at IS NULL OR next_scan_at<=?)",(datetime.now().isoformat(),)).fetchone()[0]
        runs=[dict(r) for r in conn.execute("""SELECT r.*,
            (SELECT COUNT(*) FROM analysis_tasks t WHERE t.scan_run_id=r.id AND state='completed') AS completed,
            (SELECT COUNT(*) FROM analysis_tasks t WHERE t.scan_run_id=r.id AND state='failed') AS failed,
            (SELECT COUNT(*) FROM analysis_tasks t WHERE t.scan_run_id=r.id AND state IN ('cancelled','interrupted')) AS cancelled,
            (SELECT COUNT(*) FROM analysis_tasks t WHERE t.scan_run_id=r.id AND state IN ('queued','running')) AS active
            FROM scan_runs r WHERE r.source='manual' OR r.submitted>0 OR r.errors>0 ORDER BY started_at DESC LIMIT 20""")]
        notifications={r[0]:r[1] for r in conn.execute('SELECT state,COUNT(*) FROM notification_outbox GROUP BY state')}
        options={'paused':paused(conn),'interval_minutes':interval_minutes(conn)}
        from web.services.runtime_settings import integer
        model_enabled=conn.execute("SELECT value FROM settings WHERE key='scan_model_enabled'").fetchone()
        options['model_enabled']=bool(model_enabled and model_enabled[0]=='1')
        options.update(daily_hour=integer(conn,'daily_scan_hour'),daily_minute=integer(conn,'daily_scan_minute'),focus_interval_minutes=integer(conn,'focus_scan_interval_minutes'))
        options.update(schedule='attention-v4',tiers={'soon':'每小时','week':'每交易日','fortnight':'每周','other':'每两周'},poll_seconds=60,normal_engine='rules-completed-bars')
        from web.services.two_layer_scan import sweep_history
        sweeps=sweep_history(conn)
        from web.services.visual_jobs import status as visual_status
        visual=visual_status(conn)
        notify=capture_notification_configuration(conn)
        from web.services.index_universe import status as index_status
        daily_coverage=index_status(conn)['daily_coverage']
        from web.services.premarket_schedule import capacity
        premarket=capacity(conn)
    from scheduler.engine import get_scheduler
    scheduler=get_scheduler()
    return {'counts':counts,'coverage':{'enabled':coverage[0],'ever_succeeded':coverage[1] or 0,'errors':coverage[2] or 0,'due':due,'future':coverage[0]-due},
        'visual':visual,'sweep_checks':sweeps,'progress':get_task_manager().progress(),'runs':runs,'notifications':notifications,'config':options,
        'scheduler_running':bool(scheduler and scheduler.running),'notification_config':notify,'daily_coverage':daily_coverage,'premarket':premarket}

@router.get('/visual/{job_id}')
def visual_job_detail(job_id:str):
    with get_db() as conn:
        row=conn.execute('SELECT * FROM visual_jobs WHERE id=?',(job_id,)).fetchone()
        if not row:raise HTTPException(404,'视觉待办不存在')
        item=dict(row)
        item.pop('claim_token',None)
        item['result_json']=json.loads(item['result_json']) if item['result_json'] else None
        item['events']=[dict(r) for r in conn.execute('SELECT * FROM visual_job_events WHERE job_id=? ORDER BY rowid',(job_id,))]
        return item

@router.put('/config')
def save_config(req:ScanConfig):
    with get_db() as conn:
        from web.services.runtime_settings import save
        save(conn,[('scan_interval_minutes',str(req.interval_minutes)),('scan_paused',str(int(req.paused)))])
    return {'ok':True}

@router.get('/opportunities')
def opportunities(validity:str='',review:str='',strategy_mode:Literal['standard','intent']='standard',page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100)):
    where='o.strategy_mode=?';params=[strategy_mode]
    if validity:
        if validity not in ('active','unknown','expired'):raise HTTPException(422,'有效性筛选无效')
        where+=' AND o.validity=?';params.append(validity)
    if review:
        if review not in ('new','viewed','ignored'):raise HTTPException(422,'阅读状态筛选无效')
        where+=' AND o.review_state=?';params.append(review)
    with get_db() as conn:
        total=conn.execute('SELECT COUNT(*) FROM opportunities o WHERE '+where,params).fetchone()[0]
        rows=conn.execute("""SELECT o.*,r.data_time,r.price,r.engine,q.state AS notification_state,q.attempts,q.last_error
            FROM opportunities o JOIN scan_results r ON r.id=o.latest_result_id LEFT JOIN notification_outbox q ON q.opportunity_id=o.id
            WHERE """+where+' ORDER BY o.created_at DESC,o.id LIMIT ? OFFSET ?',params+[page_size,(page-1)*page_size]).fetchall()
    return {'items':[dict(r) for r in rows],'total':total,'page':page,'total_pages':max(1,(total+page_size-1)//page_size)}

@router.get('/opportunities/{oid}')
def opportunity(oid:str):
    with get_db() as conn:
        row=conn.execute('SELECT * FROM opportunities WHERE id=?',(oid,)).fetchone()
        if not row:raise HTTPException(404,'机会不存在')
        out=dict(row)
        out['evidence']=dict(conn.execute('SELECT * FROM scan_results WHERE id=?',(row['result_id'],)).fetchone())
        out['latest']=dict(conn.execute('SELECT * FROM scan_results WHERE id=?',(row['latest_result_id'],)).fetchone())
        notification=conn.execute('SELECT * FROM notification_outbox WHERE opportunity_id=?',(oid,)).fetchone()
        out['notification']=dict(notification) if notification else {'state':'research_only','attempts':0,'last_error':'研究候选，无交易投递资格'}
    for key in ('evidence','latest'):out[key]['result']=json.loads(out[key].pop('result_json'));out[key].pop('chart_path',None);out[key]['result'].pop('chart_path',None)
    return out

@router.post('/opportunities/{oid}/annotation')
def add_annotation(oid:str):
    """Use first discovery evidence, not a later live result. Human GT is saved separately."""
    from web.routes.labels import _get_or_create_snapshot, snapshot_cutoff
    now=datetime.now().isoformat()
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute("SELECT r.*,o.stock_id AS live_stock_id FROM opportunities o JOIN scan_results r ON r.id=o.result_id WHERE o.id=?",(oid,)).fetchone()
        if not row:raise HTTPException(404,'交易提醒不存在')
        cutoff=snapshot_cutoff(row['market'],row['data_time'])
        existing=conn.execute('SELECT id FROM stocks WHERE symbol=? AND market=? AND end_date=?',(row['symbol'],row['market'],cutoff)).fetchone()
        if existing:
            return {'stock_id':existing['id'],'created':False,'end_date':cutoff}
        if not row['chart_path']:raise HTTPException(409,'提醒缺少图表，无法加入标注')
        path=Path(row['chart_path']).resolve()
        if not path.is_relative_to(config.CHARTS_DIR.resolve()) or not path.is_file():
            raise HTTPException(409,'提醒图表不存在，无法加入标注')
        with path.open('rb') as image_file:
            if image_file.read(8)!=b'\x89PNG\r\n\x1a\n':raise HTTPException(409,'提醒图表无效，无法加入标注')
        result=json.loads(row['result_json'])
        source={'symbol':row['symbol'],'market':row['market'],'symbol_name':result.get('symbol_name',''),
            'score_card_json':json.dumps(result['score_card'],ensure_ascii=False),'chart_path':str(path),
            'conclusion':result.get('conclusion',''),'position_size':result.get('position_size',''),
            'analyzed_at':row['created_at'],**result['grades']}
        sid=_get_or_create_snapshot(conn,source,cutoff,row['data_time'],source_type='opportunity_snapshot')
        tags=[r[0] for r in conn.execute('SELECT t.name FROM stock_tags st JOIN tags t ON t.id=st.tag_id WHERE st.stock_id=?',(row['live_stock_id'],))]
        assign_tags(conn,sid,list(dict.fromkeys([*tags,'交易提醒'])),now)
    return {'stock_id':sid,'created':True,'end_date':cutoff}

@router.get('/opportunities/{oid}/chart')
def chart(oid:str):
    with get_db() as conn:
        row=conn.execute('SELECT r.chart_path FROM opportunities o JOIN scan_results r ON r.id=o.result_id WHERE o.id=?',(oid,)).fetchone()
    if not row or not row[0]:raise HTTPException(404,'图表不存在')
    path=Path(row[0]).resolve()
    if not path.is_relative_to(config.CHARTS_DIR.resolve()) or not path.is_file():raise HTTPException(404,'图表不存在')
    return FileResponse(path,media_type='image/png')

@router.put('/opportunities/{oid}/review')
def review(oid:str,req:Review):
    with get_db() as conn:
        if not conn.execute('UPDATE opportunities SET review_state=? WHERE id=?',(req.state,oid)).rowcount:raise HTTPException(404,'机会不存在')
    return {'ok':True}

@router.post('/opportunities/{oid}/retry')
def retry(oid:str):
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT * FROM opportunities WHERE id=?',(oid,)).fetchone()
        if not row:raise HTTPException(404,'机会不存在')
        if not row['active'] or row['validity']!='active':raise HTTPException(409,'机会已失效或待验证，请先重新扫描')
        updated=conn.execute("UPDATE notification_outbox SET state='pending',attempts=0,next_attempt_at=?,last_error=NULL WHERE opportunity_id=? AND state IN ('failed','blocked')",(datetime.now().isoformat(),oid)).rowcount
        if not updated:raise HTTPException(409,'通知已发送或正在发送，无需重试')
    return {'ok':True}


def capture_notification_configuration(conn):
    values={r[0]:bool(r[1] and r[1].strip()) for r in conn.execute("SELECT key,value FROM settings WHERE key IN ('notify_channel','feishu_webhook_url')")}
    selected=bool(conn.execute("SELECT 1 FROM settings WHERE key='notify_channel' AND value='feishu'").fetchone())
    return {'feishu_ready':selected and values.get('feishu_webhook_url',False),'missing':[] if selected and values.get('feishu_webhook_url') else ['飞书机器人Webhook与通知渠道尚未配置']}

@router.get('/instruments/{sid}/security-status')
def security_status(sid:str):
    from web.services.security_status import state
    with get_db() as c:
        if not c.execute('SELECT 1 FROM stocks WHERE id=?',(sid,)).fetchone():raise HTTPException(404,'品种不存在')
        return {'evidence':state(c,sid),'failure_does_not_imply_suspension':True}

@router.post('/security-status/import-601198')
def import_security_status():
    from web.services.security_status import import_601198
    try:return import_601198()
    except ValueError as exc:raise HTTPException(400,str(exc))

class SecurityEvidenceChange(BaseModel):
    symbol:str=Field(min_length=1,max_length=20)
    market:Literal['cn','hk','us']
    status:Literal['suspended','tradable']
    effective_from:str
    last_trading_day:str|None=None
    source_path:str
    source_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    source_url:str
    reviewer:str=Field(min_length=1,max_length=200)
    statement:str=Field(min_length=1,max_length=2000)
    explicit_source_review:Literal[True]

@router.post('/security-status/evidence')
def change_security_status(req:SecurityEvidenceChange):
    """Explicit reviewed announcement; network failure is never status evidence."""
    from web.services.security_status import apply
    try:return apply(**req.model_dump(exclude={'explicit_source_review'}))
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc))
