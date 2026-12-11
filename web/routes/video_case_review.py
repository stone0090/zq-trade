"""Optional read-only-artifact / append-review bridge; independent of video/model workers."""
import os,json
from pathlib import Path
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import HTMLResponse,FileResponse
from fastapi.templating import Jinja2Templates
from web import config
from web.services.video_gt_workflow import Store
router=APIRouter();templates=Jinja2Templates(directory=str(Path(__file__).resolve().parents[1]/'templates'))
def enabled():return os.environ.get('ZQ_VIDEO_CASE_REVIEW_ENABLED','1')=='1'
def store():
 if not enabled():raise HTTPException(404,'视频待核入口未启用')
 return Store(os.environ.get('ZQ_VIDEO_CASE_REVIEW_DIR',str(config.DATA_DIR/'video-case-review')))
def checked(fn,*args):
 try:return fn(*args)
 except (ValueError,KeyError,OSError,TypeError) as e:raise HTTPException(422,str(e))
def catalog():
 rows=json.loads(os.environ.get('ZQ_VIDEO_CASE_REVIEW_SAVED_SOURCES','[]'))
 if not isinstance(rows,list):raise ValueError('服务器已落盘来源配置无效')
 return rows
@router.get('/api/video-case-review/status')
def status():return {'enabled':enabled(),'model_calls':0,'GT_certification':False}
@router.get('/video-case-review',response_class=HTMLResponse)
def page(request:Request,job_id:str=''):
 store();return templates.TemplateResponse(request=request,name='video_case_review.html',context={'active_page':'video-research','job_id':job_id})
@router.get('/api/video-case-review')
def listing():
 s=store();return {'packets':checked(s.list),'saved_sources':[{'id':r['id'],'label':r['label']} for r in checked(catalog)],'qualification':checked(s.audit_ledger),'exports':checked(s.exports),'qualified_GT_count':0,'count_basis':'完整审阅且来源合格的跨视频结构代表；工程夹具不计真实目标；外部声明须完整资格链，程序不认证老师语义'}
@router.post('/api/video-case-review/from-saved/{source_id}')
def saved(source_id:str):
 s=store();matches=[r for r in checked(catalog) if r['id']==source_id]
 if len(matches)!=1:raise HTTPException(404,'服务器已落盘来源未登记')
 return checked(s.register,matches[0]['artifact_dir'],matches[0]['label'])
@router.post('/api/video-case-review/from-job/{job_id}')
def job(job_id:str):
 s=store()
 from web.services.video_research import store as videos
 v=videos();j=checked(v.model_queue.get,job_id)
 if j['status'] in ('running','queued','paused') or not j.get('artifact_dir'):raise HTTPException(409,'只接收已落盘的解析结果，不影响在途任务')
 path=Path(j['artifact_dir']).resolve()
 if not path.is_relative_to((v.db.parent/'video-model-artifacts').resolve()):raise HTTPException(422,'模型结果目录不在服务器任务资料范围')
 return checked(s.register,path,'视频解析结果')
@router.get('/api/video-case-review/packets/{ident}')
def detail(ident:str):return checked(store().detail,ident)
@router.post('/api/video-case-review/packets/{ident}/review')
def review(ident:str,data:dict):return checked(store().review,ident,data)
@router.post('/api/video-case-review/packets/{ident}/admission-check')
def admission_check(ident:str):return checked(store().admission_check,ident)
@router.get('/api/video-case-review/packets/{ident}/cases/{case_id}/frames/{index}')
def frame(ident:str,case_id:str,index:int):return FileResponse(checked(store().frame,ident,case_id,index),media_type='image/png')
@router.get('/api/video-case-review/packets/{ident}/cases/{case_id}/context')
def context(ident:str,case_id:str,start_line:int|None=None,end_line:int|None=None):
 return checked(store().context,ident,case_id,start_line,end_line)

@router.post('/api/video-case-review/source')
def source(data:dict):return checked(store().register_source,data.get('candidate_source'),data.get('label','已保存候选来源'))
@router.post('/api/video-case-review/packets/{ident}/evidence')
def evidence(ident:str,data:dict):return checked(store().evidence,ident,data)
@router.post('/api/video-case-review/packets/{ident}/independent-check')
def independent_check(ident:str,data:dict):return checked(store().admit,ident,data,True)
@router.post('/api/video-case-review/packets/{ident}/admit')
def admit(ident:str,data:dict):return checked(store().admit,ident,data)
@router.post('/api/video-case-review/export')
def export(data:dict):return checked(store().export,data.get('rules_ref'))
@router.get('/api/video-case-review/exports/{ident}/public.zip')
def public(ident:str):return FileResponse(checked(store().public_zip,ident),media_type='application/zip',filename='public-model-inputs-'+ident+'.zip')
@router.get('/api/video-case-review/exports/{ident}/private-answers')
def answers(ident:str):return FileResponse(checked(store().private_answers,ident),media_type='application/json',filename='private-teacher-answers-'+ident+'.json')

@router.post('/api/video-case-review/exports/{ident}/rounds')
def rounds(ident:str):return checked(store().rounds,ident)
