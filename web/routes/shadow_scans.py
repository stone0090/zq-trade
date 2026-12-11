"""Opt-in development dispatcher; no caller-provided qualification or grades."""
from typing import Literal
from fastapi import APIRouter,HTTPException,Request,Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel,ConfigDict,Field
from web.services.scan_joint_m35.input import EventEvidence
from web import config
from web.database import get_db
from web.services import shadow_scans as service
router=APIRouter()
class Scan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    key:str=Field(min_length=1,max_length=128)
    stock_id:str=Field(min_length=1,max_length=128)
    strategy_modes:list[Literal['standard','intent']]=Field(default=['standard','intent'],min_length=1,max_length=2)
    directions:list[Literal['long','short']]=Field(default=['long'],min_length=1,max_length=2)
    setup_episode_id:str=Field(min_length=1,max_length=128)
    evaluation_stage:Literal['daily_pool','entry_review']|None=None
    parent_result_id:str|None=Field(default=None,min_length=1,max_length=128)
    parent_event_evidence:EventEvidence|None=None
    event_evidence_by_direction:dict[Literal['long','short'],EventEvidence]|None=None
    branch:Literal['key_level_breakout','key_level_pullback_breakout','key_level_pullback_reaction','poc_reliance_breakout','poc_direct_breakout']|None=None

def enabled():
    if not config.INTENT_RESEARCH_ENABLED:raise HTTPException(404,'影子研究扫描未启用')

@router.get('/research/scans')
def page(request:Request):
    enabled()
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='shadow_scans.html',context={'active_page':'research'})
@router.post('/api/research/scans',status_code=202)
def submit(req:Scan):
    enabled()
    body=req.model_dump(exclude_none=True);body['strategy_modes']=list(dict.fromkeys(body['strategy_modes']));body['directions']=list(dict.fromkeys(body['directions']))
    if 'intent' not in body['strategy_modes']:raise HTTPException(422,'研究分发需要包含意图影子模式；普通扫描请使用扫描运行')
    if not body['setup_episode_id'].strip():raise HTTPException(422,'走势标识不能为空')
    try:return service.submit(body)
    except ValueError as exc:raise HTTPException(422,str(exc))
@router.get('/api/research/scans')
def listing():
    enabled()
    with get_db() as c:
        service.migrate(c)
        ids=[r[0] for r in c.execute('SELECT id FROM research_scan_dispatches ORDER BY created_at DESC LIMIT 100')]
    return [service.view(rid) for rid in ids]
@router.get('/api/research/scans/{rid}')
def detail(rid:str):
    enabled()
    try:
        with get_db() as c:
            service.migrate(c);row=c.execute('SELECT standard_task_id FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
        if row and row[0]:service.after_standard(row[0])
        return service.view(rid)
    except ValueError as exc:raise HTTPException(404,str(exc))

@router.get('/api/research/scan-tasks/{tid}/input')
def task_input(tid:str):
    enabled()
    import json
    with get_db() as c:
        service.migrate(c)
        row=c.execute('SELECT input_json,input_sha256,input_version FROM research_scan_tasks WHERE id=?',(tid,)).fetchone()
    if not row:raise HTTPException(404,'研究任务不存在')
    payload=json.loads(row['input_json'])
    if service.digest(payload)!=row['input_sha256']:raise HTTPException(409,'冻结输入SHA不一致')
    return {'input_version':row['input_version'],'input_sha256':row['input_sha256'],'input':json.loads(row['input_json']),
            'quality_verified':False,'notification_eligible':False}

@router.get('/api/research/scan-tasks/{tid}/model-chart')
def model_chart(tid:str):
    enabled()
    with get_db() as c:
        service.migrate(c)
        row=c.execute('SELECT model_chart_png,model_chart_sha256,input_json,input_sha256,input_version FROM research_scan_tasks WHERE id=?',(tid,)).fetchone()
    if not row or not row[0]:raise HTTPException(404,'该历史输入没有独立模型图，不自动重建')
    import hashlib,json
    payload=json.loads(row['input_json'])
    if service.digest(payload)!=row['input_sha256'] or payload.get('model_chart_sha256')!=row['model_chart_sha256']:raise HTTPException(409,'模型图与冻结输入绑定不一致')
    if hashlib.sha256(row[0]).hexdigest()!=row[1]:raise HTTPException(409,'模型图片SHA不一致')
    return Response(content=row[0],media_type='image/png',headers={'ETag':row[1]})

@router.get('/api/research/event-extractions/{ident}')
def event_extraction(ident:str):
    enabled()
    import json
    with get_db() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_event_extractions'").fetchone():raise HTTPException(404,'没有模型事件提取记录')
        row=c.execute('SELECT record_json,record_sha256 FROM research_event_extractions WHERE id=?',(ident,)).fetchone()
    if not row:raise HTTPException(404,'模型事件提取记录不存在')
    value=json.loads(row[0])
    if service.digest(value)!=row[1]:raise HTTPException(409,'模型事件提取记录SHA不一致')
    return {'id':ident,'record_sha256':row[1],'record':value,'quality_verified':False,'notification_eligible':False}

@router.get('/api/research/scans/{rid}/parent-input')
def parent_input(rid:str):
    """Exact persisted parent artifacts; never rebuild from the stock cache."""
    enabled()
    import json
    from pathlib import Path
    from web.services.scan_context import load
    with get_db() as c:
        service.migrate(c)
        dispatch=c.execute('SELECT standard_task_id FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
        if not dispatch:raise HTTPException(404,'研究请求不存在')
        tid=dispatch[0]
        if not tid:raise HTTPException(409,'该请求没有新提交的父扫描任务')
        task=c.execute('SELECT state,scan_run_id FROM analysis_tasks WHERE id=?',(tid,)).fetchone()
        if not task or task['state']!='completed':raise HTTPException(409,'父任务尚未完成或已失效')
        try:context=load(c,tid)
        except ValueError as exc:raise HTTPException(409,str(exc))
        result=c.execute('SELECT id,result_json FROM scan_results WHERE task_id=?',(tid,)).fetchone()
    if not result:raise HTTPException(409,'确切父结果缺失')
    source=json.loads(result['result_json']);joint=source['score_card'].get('joint_judgement') or {}
    directory=Path(joint.get('artifact_directory') or '').resolve()
    if not directory.is_relative_to(config.CHARTS_DIR.resolve()) or not (directory/'input.json').is_file():raise HTTPException(409,'父公开输入缺档')
    public=json.loads((directory/'input.json').read_text())
    binding=joint.get('input_binding') or {}
    if public.get('input_sha256')!=service.digest({k:v for k,v in public.items() if k!='input_sha256'}) or any(public.get(k)!=v for k,v in binding.items()) or public.get('task_id')!=tid or source['score_card'].get('scan_task_context')!=context:raise HTTPException(409,'父输入或范围绑定不一致')
    evidence=source['score_card']['input_evidence']
    if not (directory/'source_dataset.json').is_file() or service.digest(json.loads((directory/'source_dataset.json').read_text()))!=evidence.get('sha256') or service.digest(evidence['dataset'])!=public.get('source_sha256') or evidence.get('sha256')!=public.get('source_sha256'):raise HTTPException(409,'父原始行情绑定不一致')
    import hashlib
    if not (directory/'input.png').is_file() or hashlib.sha256((directory/'input.png').read_bytes()).hexdigest()!=public.get('image_sha256'):raise HTTPException(409,'父PNG缺档或SHA不一致')
    return {'parent_task_id':tid,'scan_run_id':task['scan_run_id'],'source_result_id':result['id'],
            'parent_result_sha256':service.digest(source),'task_context':context,'public_input':public,
            'market_data_provenance':source['score_card'].get('market_data_provenance'),
            'artifact_directory':str(directory),'model_called':(directory/'request.json').exists(),
            'quality_verified':False,'notification_eligible':False}
