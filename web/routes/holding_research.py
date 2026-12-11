"""Optional research-only route, isolated even when enabled."""
import os
from pathlib import Path
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel,Field,ConfigDict
from web.services.holding_research import Store,Conflict
from web import config
router=APIRouter()

def store():
    if os.environ.get('ZQ_HOLDING_RESEARCH_ENABLED')!='1':raise HTTPException(404,'研究原型未启用')
    path=os.environ.get('ZQ_HOLDING_RESEARCH_DB')
    if not path:raise HTTPException(503,'请指定独立研究库')
    target=Path(path).expanduser().resolve()
    if target==Path(config.DB_PATH).resolve() or target==config.ROOT_DIR/'data/zqtrade.db':raise HTTPException(503,'研究库必须与业务库隔离')
    return Store(target)

class Command(BaseModel):
    model_config=ConfigDict(extra='forbid')
    key:str=Field(min_length=1,max_length=128)
    kind:Literal['lot','observation','ttp_assessment','candidate','review','protection','fill','correction','exit_policy','active_exit_review','exit_suggestion']
    data:dict

@router.get('/research/holdings')
def page(request:Request,s:Store=Depends(store)):
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='holding_research.html',context={'active_page':'research','plan_research_enabled':os.environ.get('ZQ_PLAN_RESEARCH_ENABLED')=='1'})

@router.get('/api/research/holdings')
def list_lots(s:Store=Depends(store)):return s.get()

@router.get('/api/research/holdings/export')
def export(s:Store=Depends(store)):
    return JSONResponse(s.export(),headers={'Content-Disposition':'attachment; filename="holding-research.json"'})

@router.get('/api/research/holdings/{lot_id}')
def get_lot(lot_id:str,s:Store=Depends(store)):
    try:return s.get(lot_id)
    except KeyError:raise HTTPException(404,'逐笔记录不存在')

@router.post('/api/research/holdings/command')
def command(req:Command,s:Store=Depends(store)):
    if len(str(req.data))>2000000:raise HTTPException(413,'研究输入过大')
    try:return s.command(req.key,req.kind,req.data)
    except Conflict as e:raise HTTPException(409,str(e))
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:raise HTTPException(422,str(e))
