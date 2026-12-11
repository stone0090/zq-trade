"""Separate acquisition UI/API; does not mutate video review routes."""
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel,Field,ConfigDict
from web import config
from web.services.video_research import store
from web.services import video_acquisition as acquisition
router=APIRouter()
class Selection(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source_ids:list[str]=Field(min_length=1,max_length=50)
class Source(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:str
    source_kind:str='weekly_video'
    source_date:str|None=None
class Manifest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    path:str
class Directory(BaseModel):
    model_config=ConfigDict(extra='forbid')
    root:str
def checked(fn,*args):
    try:return fn(*args)
    except KeyError:raise HTTPException(404,'来源不存在')
    except (ValueError,OSError) as e:raise HTTPException(400,str(e))
@router.get('/video-acquisition')
def page(request:Request):
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='video_acquisition.html',context={'active_page':'video-research'})
@router.get('/api/video-acquisition')
def status():
    s=store();data=acquisition.catalog()
    items=s.list()
    with s.connect() as c:
        exists=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='acquisition_validations'").fetchone()
        validated={r[0] for r in c.execute('SELECT DISTINCT video_id FROM acquisition_validations')} if exists else set()
    for row in items:row['local_full_decode_reported']=row['id'] in validated
    return {**data,'managed_root':s.settings()['root'],'web_items':items,'recording_links':acquisition.recording_links(s)}
@router.post('/api/video-acquisition/associate-recording')
def associate(body:Manifest):return checked(acquisition.associate_recording,store(),body.path)
@router.put('/api/video-acquisition/settings')
def settings(body:Directory):return checked(store().set_root,body.root)
@router.post('/api/video-acquisition/mirror')
def mirror(body:Selection):return {'items':checked(acquisition.mirror_selected,store(),body.source_ids),'automatic_download_started':False}
@router.post('/api/video-acquisition/link')
def link(body:Source):
    bound=checked(acquisition.bridge.identity,body.source)
    if not bound:raise HTTPException(400,'此入口仅接收ChartPlayers页面链接；本地文件请使用导入入口')
    known=next((r for r in acquisition.catalog()['items'] if r['source_id']==bound[0]),None)
    if known:
        if known['source_kind']!=body.source_kind or (body.source_date is not None and body.source_date!=known['date']):raise HTTPException(400,'现有来源类型或日期不一致')
        return {'items':checked(acquisition.mirror_selected,store(),[bound[0]]),'automatic_download_started':False}
    return {'items':checked(store().submit,[bound[1]],body.source_kind,False,body.source_date)}
@router.post('/api/video-acquisition/local')
def local(body:Source):return {'items':checked(store().submit,[body.source],body.source_kind,True)}
@router.post('/api/video-acquisition/{ident}/sync')
def sync(ident:str):return checked(store().sync_chartplayers,ident)
@router.post('/api/video-acquisition/{ident}/verify')
def verify(ident:str):return checked(store().queue_chartplayers_verify,ident)
@router.post('/api/video-acquisition/{ident}/verify-local')
def verify_local(ident:str):return checked(acquisition.local_validation,store(),ident)
@router.get('/api/video-acquisition/{ident}/file')
def file(ident:str):
    path=checked(acquisition.readback,store(),ident)
    return FileResponse(path,media_type='video/mp4' if path.suffix=='.mp4' else None)
