"""Optional qualification workflow; separate append-only ledger, no notification dispatch."""
import os
from pathlib import Path
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from web import config
from web.services.qualification import Store
router=APIRouter()
templates=Jinja2Templates(directory=str(Path(__file__).resolve().parents[1]/'templates'))
def enabled():return os.environ.get('ZQ_QUALIFICATION_ENABLED','0')=='1'
def store():
 if not enabled():raise HTTPException(404,'资格复核功能未启用')
 return Store(os.environ.get('ZQ_QUALIFICATION_DB',str(Path(config.DB_PATH).parent/'qualification.db')),config.DB_PATH,os.environ.get('ZQ_QUALIFICATION_ARTIFACT_ROOT',str(config.CHARTS_DIR)))
def call(fn,*args):
 try:return fn(*args)
 except (ValueError,KeyError,TypeError,OSError) as e:raise HTTPException(422,str(e))
@router.get('/api/qualification/status')
def status():return {'enabled':enabled(),'notification_eligible':False,'capability_verified':False}
@router.get('/api/qualification/result/{result_id}')
def result_qualification(result_id:str):
 from web.services.qualification_reader import for_result
 return call(for_result,result_id)
@router.get('/qualification',response_class=HTMLResponse)
def page(request:Request,result_id:str=''):
 store();return templates.TemplateResponse(request=request,name='qualification.html',context={'active_page':'settings','result_id':result_id})
@router.get('/api/qualification/policies')
def policies():return call(store().list_records,'policy')
@router.post('/api/qualification/policies')
def policy(data:dict):return {'policy_ref':call(store().policy,data)}
@router.post('/api/qualification/register/{result_id}')
def register(result_id:str):return {'result_ref':call(store().register,result_id)}
@router.get('/api/qualification/records/{ident}')
def record(ident:str):return call(store().get,ident)
@router.post('/api/qualification/reviews')
def review(data:dict):return {'review_ref':call(store().review,data)}
@router.post('/api/qualification/revoke/{ident}')
def revoke(ident:str,data:dict):return {'revocation_ref':call(store().revoke,ident,data.get('reason'))}
@router.post('/api/qualification/evaluate')
def evaluate(data:dict):
 if any(k in data for k in ('base_checks','answer','capability')):raise HTTPException(422,'来源门及模型输出由服务器读取，不接受客户端声明')
 return call(lambda:store().evaluate_saved(data['result_ref'],data['review_ref']))
