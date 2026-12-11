"""Local video research API; intentionally no trading or GT certification endpoints."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from web.services.video_research import store

router = APIRouter(prefix='/api/video-research',tags=['video-research'])
class Sources(BaseModel):
    sources: list[str] = Field(min_length=1,max_length=50)
    source_kind: str = 'course_video'
    source_date: str | None = None
class Directory(BaseModel):
    root: str
class Interval(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
def checked(fn, *args):
    try:
        return fn(*args)
    except KeyError:
        raise HTTPException(404,'视频任务不存在')
    except (ValueError,OSError) as e:
        raise HTTPException(400,str(e))
@router.get('')
def listing():
    return {'items':store().list(),'settings':store().settings(),'full_runs':store().full_runs(),'model_jobs':store().model_queue.list()}
@router.put('/settings')
def settings(body: Directory):
    return checked(store().set_root,body.root)
@router.post('/download')
def download(body: Sources):
    return {'items':checked(store().submit,body.sources,body.source_kind,False,body.source_date)}
@router.post('/import')
def local_import(body: Sources):
    return {'items':checked(store().submit,body.sources,body.source_kind,True)}
@router.post('/{ident}/analyze')
def analyze(ident: str, body: Interval):
    return checked(store().queue_analysis,ident,body.start,body.end)
@router.post('/{ident}/retry')
def retry(ident: str):
    return checked(store().retry,ident)
@router.get('/{ident}/evidence')
def evidence(ident: str):
    from pathlib import Path
    import json
    row = checked(store().get,ident)
    if row['stage'] != 'analyzed':
        raise HTTPException(409,'证据分析尚未完成')
    out = Path(row['analysis_dir'])
    return {name:json.loads((out/file).read_text()) for name,file in (
        ('manifest','pipeline.json'),('evidence','evidence.json'),('rule_cues','rule_cues.json'),
        ('private_gt_candidates','private_gt_candidates.json'))}

@router.post("/{ident}/model-review")
def model_review(ident: str):
    return checked(store().queue_model_review,ident)

@router.get('/{ident}/frames/{index}')
def frame(ident: str, index: int):
    from pathlib import Path
    from fastapi.responses import FileResponse
    import hashlib
    data = evidence(ident)
    frames = data['evidence']['frames']
    if index < 0 or index >= len(frames):
        raise HTTPException(404,'画面不存在')
    item = frames[index]
    path = Path(item['path']).resolve()
    root = Path(checked(store().get,ident)['analysis_dir']).resolve()
    if not path.is_relative_to(root) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
        raise HTTPException(409,'画面来源或指纹不匹配')
    return FileResponse(path, media_type='image/png')

class FullPlan(BaseModel):
    chunk_seconds: float = Field(default=300,gt=0,allow_inf_nan=False)
    overlap_seconds: float = Field(default=15,ge=0,allow_inf_nan=False)
class FullBatch(FullPlan):
    ids: list[str] = Field(min_length=1,max_length=50)
@router.post('/{ident}/full-analysis')
def full_analysis(ident: str, body: FullPlan):
    return checked(store().queue_full,ident,body.chunk_seconds,body.overlap_seconds)
@router.post('/full-analysis-batch')
def full_analysis_batch(body: FullBatch):
    items=[];errors=[]
    for ident in dict.fromkeys(body.ids):
        try:items.append(store().queue_full(ident,body.chunk_seconds,body.overlap_seconds))
        except (ValueError,KeyError) as e:errors.append({'id':ident,'error':str(e)})
    return {'items':items,'errors':errors}
@router.get('/full-runs/{ident}')
def full_run(ident: str):
    return checked(store().full_run,ident)
@router.post('/full-runs/{ident}/resume')
def resume_full(ident: str):
    return checked(store().resume_full,ident)
@router.get('/chunks/{ident}/evidence')
def chunk_evidence(ident: str):
    from pathlib import Path
    import json
    item=checked(store().chunk,ident)
    if item['stage'] not in ('completed','completed_silent'):raise HTTPException(409,'分块尚未完成')
    out=Path(item['analysis_dir'])
    return {name:json.loads((out/file).read_text()) for name,file in (
        ('manifest','pipeline.json'),('evidence','evidence.json'),('rule_cues','rule_cues.json'),
        ('private_gt_candidates','private_gt_candidates.json'))}
@router.get('/chunks/{ident}/frames/{index}')
def chunk_frame(ident: str,index: int):
    from pathlib import Path
    from fastapi.responses import FileResponse
    import hashlib
    data=chunk_evidence(ident);frames=data['evidence']['frames']
    if index<0 or index>=len(frames):raise HTTPException(404,'画面不存在')
    f=frames[index];p=Path(f['path']).resolve();root=Path(checked(store().chunk,ident)['analysis_dir']).resolve()
    if not p.is_relative_to(root) or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=f['sha256']:
        raise HTTPException(409,'画面来源或指纹不匹配')
    return FileResponse(p,media_type='image/png')


class ModelSettings(BaseModel):
    base_url: str
    model_name: str
    execution_enabled: bool = False
    max_tokens: int = Field(default=4096,ge=256,le=8192)
    thinking_budget: int | None = Field(default=None,ge=1,le=8191,strict=True)
    temperature: float = Field(default=0,ge=0,le=1,allow_inf_nan=False)
    max_frames: int = Field(default=16,ge=0,le=32)
    enable_thinking: bool = True
    read_timeout_seconds: int = Field(default=900,ge=60,le=1800)
    request_deadline_seconds: int = Field(default=1800,ge=60,le=3600)
    transport_protocol: str = 'json_v1'
    output_schema_version: str = 'v4'
@router.put('/model/settings')
def model_settings(body: ModelSettings):
    return checked(store().model_queue.configure,body.model_dump())
@router.get('/model/jobs/{ident}')
def model_job(ident: str):
    return checked(store().model_queue.artifacts,ident)
@router.get('/model/jobs/{ident}/context-review')
def model_context_review(ident: str):
    return checked(store().model_queue.context_review,ident)

@router.get('/model/jobs/{ident}/support-review')
def support_review_detail(ident: str):
    from web.services.video_support_review import SupportReview
    return checked(SupportReview(store()).detail,ident)

@router.post('/model/jobs/{ident}/support-review')
def support_review_append(ident: str, body: dict):
    from web.services.video_support_review import SupportReview
    return checked(SupportReview(store()).append,ident,body)

@router.get('/model/jobs/{ident}/support-review/frames/{frame_id}')
def support_review_frame(ident: str,frame_id: int):
    from web.services.video_support_review import SupportReview
    from fastapi.responses import FileResponse
    return FileResponse(checked(SupportReview(store()).frame,ident,frame_id),media_type='image/png')

@router.get('/model/jobs/{ident}/support-review/audio/{source_line}')
def support_review_audio(ident: str,source_line: int):
    from web.services.video_support_review import SupportReview
    from fastapi.responses import FileResponse
    path,metadata=checked(SupportReview(store()).audio,ident,source_line)
    return FileResponse(path,media_type='audio/wav',headers={'X-Audio-SHA256':metadata['audio_sha256'],'X-Audio-Time-Basis':'registered-media-only'})

@router.get('/model/jobs/{ident}/support-review/audio/{source_line}/metadata')
def support_review_audio_metadata(ident: str,source_line: int):
    from web.services.video_support_review import SupportReview
    return checked(SupportReview(store()).audio,ident,source_line)[1]

@router.get('/model/jobs/{ident}/support-review/page')
def support_review_page(ident: str,request: Request):
    from pathlib import Path
    from fastapi.templating import Jinja2Templates
    from web.services.video_support_review import SupportReview
    checked(SupportReview(store()).source,ident)
    templates=Jinja2Templates(directory=str(Path(__file__).resolve().parents[1]/'templates'))
    return templates.TemplateResponse(request=request,name='video_support_review.html',context={'active_page':'video-research','job_id':ident})
@router.post('/model/jobs/{ident}/prepare')
def model_prepare(ident: str):
    return checked(store().model_queue.prepare,ident)
class ModelExecution(BaseModel):
    confirm_remote_idle: bool = False
@router.post('/model/jobs/{ident}/execute')
def model_execute(ident: str, body: ModelExecution | None = None):
    return checked(store().model_queue.execute,ident,body.confirm_remote_idle if body else False)
@router.post('/model/jobs/{ident}/pause')
def model_pause(ident: str):
    return checked(store().model_queue.pause,ident)
@router.post('/chunks/{ident}/model-review')
def chunk_model_review(ident: str):
    return checked(store().queue_chunk_model_review,ident)

class CompletedPlanImport(BaseModel):
    plan_path: str
    failed_attempt_dirs: dict[str,list[str]] = Field(default_factory=dict)
    allow_partial_attempts: bool = False
@router.post('/import-completed-plan')
def import_completed_plan(body: CompletedPlanImport):
    return checked(store().import_completed_plan,body.plan_path,body.failed_attempt_dirs,body.allow_partial_attempts)

@router.post('/full-runs/{ident}/prepare-model-inputs')
def prepare_full_model_inputs(ident: str):
    return checked(store().prepare_full_model_inputs,ident)

class SupplementFrames(BaseModel):
    manifest_path: str
@router.get('/chunks/{ident}/input-revisions')
def input_revisions(ident: str):
    return checked(store().revisions,ident)
@router.post('/chunks/{ident}/supplement-frames')
def supplement_frames(ident: str, body: SupplementFrames):
    return checked(store().supplement_frames,ident,body.manifest_path)

class FrameRefresh(BaseModel):
    step: float = Field(default=2,ge=.5,le=30,allow_inf_nan=False)
    fallback: float = Field(default=30,ge=.5,le=120,allow_inf_nan=False)
    local_threshold: float = Field(default=.025,gt=0,le=1,allow_inf_nan=False)
    min_spacing: float = Field(default=4,ge=0,le=120,allow_inf_nan=False)
@router.post('/chunks/{ident}/refresh-frames')
def refresh_frames(ident: str, body: FrameRefresh):
    return checked(store().refresh_chunk_frames,ident,body.step,body.fallback,body.local_threshold,body.min_spacing)


@router.post('/{ident}/chartplayers/sync')
def chartplayers_sync(ident:str):
    return checked(store().sync_chartplayers,ident)

@router.post('/{ident}/chartplayers/verify')
def chartplayers_verify(ident:str):
    return checked(store().queue_chartplayers_verify,ident)


class SourceRegistration(BaseModel):
    date:str|None=None

@router.post('/{ident}/chartplayers/register')
def chartplayers_register(ident:str,body:SourceRegistration):
    return checked(store().register_chartplayers,ident,body.date,True)
