"""Optional isolated plan research API. Reads business evidence, never writes GT."""
import base64,json,os,sqlite3
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request
from fastapi.responses import JSONResponse,Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel,ConfigDict,Field
from web import config
from web.database import get_db
from web.services.plan_research import Store,digest
from web.services.holding_research import Conflict
from core.decision import decision_for_result, resolve_analysis_direction
router=APIRouter()

def capture(kind,record_id):
    if kind=='intent':
        if not config.INTENT_RESEARCH_ENABLED:raise ValueError('意图标注研究未启用')
        from web.services import intent_research as intent
        from web.database import get_connection
        with get_connection() as conn:
            intent.migrate(conn);case=intent.view(conn,record_id);row=intent.get_case(conn,record_id)
        if case['decision']['stale_issues']:raise ValueError('意图来源已失效，需重新冻结审核')
        dataset=case['input']['dataset'];png=intent.render_png(dataset)  # Derive from sealed bars; never trust a mutable cached PNG.
        return {'kind':'intent','source_record_id':record_id,'symbol':case['symbol'],'market':case['market'],
            'data_cutoff':case['cutoff'],'timeframe':dataset['period'],'input_sha256':digest(dataset),
            'dataset':dataset,'decision':{'mode':'intent','grades':{},'analysis':case['decision'],'alert':{'eligible':False}},
            'analysis_direction':case['direction'],'strategy_mode':'intent','analysis_ref':case['id'],
            'intent_input_sha256':case['input_sha256'],'intent_source_sha256':case['source_sha256'],
            'intent_revision':case['revision'],'current_input_sha256':digest(dataset),'current_entry_eligible':False,
            'chart_base64':base64.b64encode(png).decode(),'chart_sha256':__import__('hashlib').sha256(png).hexdigest(),
            'linked_ids':{'intent_case_id':record_id},'instrument_disabled':False,
            'source_level':'人工意图开发研究；不是老师GT','teacher_audio_verified':False}
    with get_db() as c:
        if kind=='opportunity':
            r=c.execute('SELECT r.*,o.id AS opportunity_id,o.active,o.latest_result_id,s.monitoring_state FROM opportunities o JOIN scan_results r ON r.id=o.result_id JOIN stocks s ON s.id=o.stock_id WHERE o.id=?',(record_id,)).fetchone()
            if not r:raise ValueError('提醒来源不存在')
            r=dict(r);result=json.loads(r['result_json']);card=result['score_card'];symbol=r['symbol'];market=r['market'];cutoff=r['data_time'];path=r['chart_path'];linked={'opportunity_id':r['opportunity_id'],'scan_result_id':r['id'],'stock_id':r['stock_id']};disabled=r['monitoring_state']!='enabled' or not r['active']
            latest=json.loads(c.execute('SELECT result_json FROM scan_results WHERE id=?',(r['latest_result_id'],)).fetchone()[0])
        elif kind in ('instrument','annotation'):
            r=c.execute('SELECT * FROM stocks WHERE id=?',(record_id,)).fetchone()
            if not r:raise ValueError('品种或标注来源不存在')
            r=dict(r)
            if (kind=='instrument')!=(r['end_date'] is None):raise ValueError('来源类型与截止快照不一致')
            card=json.loads(r['score_card_json'] or '{}');symbol=r['symbol'];market=r['market'];cutoff=r['kline_end_time'];path=r['chart_path'];linked={'stock_id':r['id'],'snapshot_id':r['id'] if r['end_date'] else None}
            result={'score_card':card,'grades':{k:r[k] for k in ('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade')},'mode':card.get('analysis_metadata',{}).get('mode','standard'),'position_size':r['position_size'],'last_data_time':cutoff}
            result['direction']=resolve_analysis_direction(result)
            disabled=kind=='instrument' and r['monitoring_state']!='enabled'
        else:raise ValueError('来源类型无效')
    evidence=card.get('input_evidence',{});dataset=evidence.get('dataset')
    if not dataset or digest(dataset)!=evidence.get('sha256'):raise ValueError('来源缺少完整可校验冻结OHLC，请先完成分析')
    png=Path(path or '').resolve()
    if not png.is_relative_to(config.CHARTS_DIR.resolve()) or not png.is_file():raise ValueError('来源图表不可核验')
    content=png.read_bytes()
    if not content.startswith(b'\x89PNG\r\n\x1a\n') or len(content)>5_000_000:raise ValueError('来源PNG格式或大小无效')
    raw=datetime.fromisoformat(cutoff)
    if raw.tzinfo is None:raw=raw.replace(tzinfo=ZoneInfo({'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}[market]))
    import hashlib
    current=latest if kind=='opportunity' else result
    metadata=card.get('analysis_metadata',{})
    identity_bound=(kind=='opportunity' and 'mode' in result and 'direction' in result) or ('mode' in metadata and 'direction' in metadata)
    identity_bound=identity_bound and resolve_analysis_direction(result) in ('long','short')
    return {'kind':kind,'source_record_id':record_id,'analysis_identity_bound':identity_bound,'strategy_mode':result.get('mode','standard'),'analysis_ref':metadata.get('task_id') or record_id,'symbol':symbol,'market':market,'data_cutoff':raw.isoformat(),'timeframe':dataset['period'],'input_sha256':evidence['sha256'],'dataset':dataset,'decision':decision_for_result(result),'analysis_direction':resolve_analysis_direction(result),'current_entry_eligible':decision_for_result(current)['alert']['eligible'],'current_input_sha256':current['score_card'].get('input_evidence',{}).get('sha256'),'chart_base64':base64.b64encode(content).decode(),'chart_sha256':hashlib.sha256(content).hexdigest(),'linked_ids':linked,'instrument_disabled':disabled,'source_level':'系统冻结分析；不是老师GT','teacher_audio_verified':False}

def holding_store():
    from web.routes.holding_research import store
    return store()
def current_lot(lid):
    try:return holding_store().get(lid)
    except HTTPException:raise ValueError('人工研究持仓连接不可用')
def frozen_lot(lid):
    l=current_lot(lid)
    return {k:l.get(k) for k in ('id','symbol','market','direction','entry','initial_stop','R0','quantity','currency','style','rule_version','breakeven_policy')} | {'source_label':'人工研究填报，未连接真实账户'}

def store():
    if os.environ.get('ZQ_PLAN_RESEARCH_ENABLED')!='1':raise HTTPException(404,'计划研究未启用')
    raw=os.environ.get('ZQ_PLAN_RESEARCH_DB')
    if not raw:raise HTTPException(503,'需要独立计划研究库')
    p=Path(raw).expanduser().resolve();blocked={Path(config.DB_PATH).resolve(),config.ROOT_DIR/'data/zqtrade.db'}
    holding=os.environ.get('ZQ_HOLDING_RESEARCH_DB')
    if holding:blocked.add(Path(holding).expanduser().resolve())
    if p in blocked:raise HTTPException(503,'计划库必须与业务库和持仓库隔离')
    return Store(p,origin_lookup=capture,lot_lookup=current_lot)

class Command(BaseModel):
    model_config=ConfigDict(extra='forbid')
    key:str=Field(min_length=1,max_length=128)
    kind:Literal['create','revision','review','state','quote','read','retry_delivery']
    data:dict

@router.get('/research/plans')
def page(request:Request,s:Store=Depends(store)):
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='plan_research.html',context={'active_page':'research','recovery_enabled':True,'live_quotes_enabled':os.environ.get('ZQ_PLAN_RESEARCH_LIVE_QUOTES')=='1','holding_enabled':os.environ.get('ZQ_HOLDING_RESEARCH_ENABLED')=='1'})
@router.get('/api/research/plans')
def plans(s:Store=Depends(store)):return s.get()
@router.get('/api/research/plans/sources')
def sources(s:Store=Depends(store)):
    with get_db() as c:
        items=[dict(r) for r in c.execute('SELECT id,symbol,market,end_date,monitoring_state,kline_end_time FROM stocks WHERE score_card_json IS NOT NULL ORDER BY created_at DESC LIMIT 100')]
        opportunities=[dict(r) for r in c.execute('SELECT id,symbol,market,created_at,strategy_mode,direction,setup_episode_id FROM opportunities ORDER BY created_at DESC LIMIT 100')]
    
    intent_cases=[]
    if config.INTENT_RESEARCH_ENABLED:
        from web.database import get_connection
        from web.services.intent_research import migrate
        with get_connection() as conn:
            migrate(conn);intent_cases=[dict(r) for r in conn.execute('SELECT id,symbol,cutoff,config_json,created_at FROM intent_cases ORDER BY cutoff DESC')]
    return {'stocks':items,'opportunities':opportunities,'intent_cases':intent_cases,'holding_lots':[{'id':l['id'],'symbol':l['symbol'],'entry':l['entry'],'R0':l['R0'],'remaining':l['remaining'],'label':'人工研究填报，未连接真实账户'} for l in holding_store().get()] if os.environ.get('ZQ_HOLDING_RESEARCH_ENABLED')=='1' else []}
@router.get('/api/research/plans/export')
def export(s:Store=Depends(store)):return JSONResponse(s.export(),headers={'Content-Disposition':'attachment; filename="plan-research.json"'})
@router.get('/api/research/plans/source-identity/{kind}/{record_id}')
def source_identity(kind:str,record_id:str,s:Store=Depends(store)):
    try:
        source=capture(kind,record_id)
        return {k:source.get(k) for k in ('kind','strategy_mode','analysis_direction','analysis_identity_bound','analysis_ref','data_cutoff')}
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(422,str(exc))
@router.post('/api/research/plans/tick')
def tick(fail_sink:bool=False,s:Store=Depends(store)):
    if fail_sink and os.environ.get('ZQ_PLAN_RESEARCH_ALLOW_FAILURE_INJECTION')!='1':raise HTTPException(422,'本地故障注入未启用')
    return s.tick(fail_sink=fail_sink)
@router.get('/api/research/plans/feed-status')
def feed_status(s:Store=Depends(store)):
    from web.services.research_live import status
    return status()

@router.post('/api/research/plans/refresh-quotes')
def refresh_quotes(s:Store=Depends(store)):
    from web.services.research_live import refresh_quotes as refresh
    try:return refresh(s)
    except ValueError as e:raise HTTPException(422,str(e))

@router.get('/api/research/plans/{pid}')
def plan(pid:str,s:Store=Depends(store)):
    try:return s.get(pid)
    except KeyError:raise HTTPException(404,'计划不存在')
@router.get('/api/research/plans/{pid}/chart')
def chart(pid:str,s:Store=Depends(store)):
    try:return Response(base64.b64decode(s.get(pid)['origin']['chart_base64']),media_type='image/png')
    except KeyError:raise HTTPException(404,'计划不存在')
@router.post('/api/research/plans/command')
def command(req:Command,s:Store=Depends(store)):
    if len(str(req.data))>200000:raise HTTPException(413,'计划输入过长')
    try:
        origin=capture(req.data['source_kind'],req.data['source_record_id']) if req.kind=='create' or (req.kind=='revision' and req.data.get('refresh_source')) else None
        lot=frozen_lot(req.data['lot_id']) if req.kind in ('create','revision') and req.data.get('lot_id') else None
        return s.command(req.key,req.kind,req.data,origin=origin,lot=lot)
    except Conflict as e:raise HTTPException(409,str(e))
    except (ValueError,KeyError,TypeError,AttributeError) as e:raise HTTPException(422,str(e))

class Recovery(BaseModel):
    model_config=ConfigDict(extra='forbid')
    plan_backup:dict
    holding_backup:dict|None=None


def recovery_path(s,copy_id):
    import re
    if not re.fullmatch('[a-f0-9]{32}',copy_id):raise HTTPException(404,'恢复副本不存在')
    path=s.path.parent/'plan-restores'/copy_id
    if not (path/'complete.json').is_file():raise HTTPException(404,'恢复副本不存在')
    return path

@router.post('/api/research/plans/restore-copy')
def restore_copy(req:Recovery,s:Store=Depends(store)):
    """Always creates a fresh, read-only replay copy; never overwrite active stores."""
    import uuid,shutil
    from web.services.holding_research import Store as Holdings
    if len(json.dumps(req.model_dump()))>25_000_000:raise HTTPException(413,'备份超过25MB')
    copy_id=uuid.uuid4().hex;path=s.path.parent/'plan-restores'/copy_id
    try:
        path.mkdir(parents=True,exist_ok=False)
        h=Holdings(path/'holding.db')
        if req.holding_backup is not None:h.restore(req.holding_backup)
        p=Store(path/'plans.db',lot_lookup=h.get);p.restore(req.plan_backup)
        linked={v['revision']['data']['lot']['id'] for v in p.get() if v['revision']['data'].get('lot')}
        missing=[]
        for lid in linked:
            try:h.get(lid)
            except KeyError:missing.append(lid)
        info={'copy_id':copy_id,'created_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'read_only':True,'plan_sha256':p.export()['sha256'],'holding_sha256':h.export()['sha256'],'missing_lots':missing,'automatic_evaluation':False,'active_DB_overwritten':False}
        (path/'complete.json').write_text(json.dumps(info,ensure_ascii=False))
        return {**info,'view_url':'/research/plans/restored/'+copy_id}
    except (ValueError,KeyError,TypeError,Conflict,sqlite3.Error) as e:
        shutil.rmtree(path,ignore_errors=True);raise HTTPException(422,'备份未恢复：'+str(e))

@router.get('/research/plans/restored/{copy_id}')
def restored_page(copy_id:str,request:Request,s:Store=Depends(store)):
    from web.services.holding_research import Store as Holdings
    path=recovery_path(s,copy_id);h=Holdings(path/'holding.db');p=Store(path/'plans.db',lot_lookup=h.get)
    items=[]
    for v in p.get():
        lot=v['revision']['data'].get('lot');current=None
        if lot:
            try:current=h.get(lot['id'])
            except KeyError:pass
        items.append({'plan':v,'lot':current})
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='plan_recovery.html',context={'active_page':'research','info':json.loads((path/'complete.json').read_text()),'items':items})

@router.get('/api/research/plans/restored/{copy_id}/{pid}/chart')
def restored_chart(copy_id:str,pid:str,s:Store=Depends(store)):
    path=recovery_path(s,copy_id)
    try:return Response(base64.b64decode(Store(path/'plans.db').get(pid)['origin']['chart_base64']),media_type='image/png')
    except KeyError:raise HTTPException(404,'恢复计划不存在')
