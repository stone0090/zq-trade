"""Optional local image judgement plus source/numeric code guards. No GT inputs."""
import base64,json,uuid,io
from pathlib import Path
from urllib.parse import urlparse
from web.database import get_db


def settings():
 with get_db() as c:return {r[0]:r[1] for r in c.execute("SELECT key,value FROM settings WHERE key LIKE 'scan_model_%'")}

def validate_local_url(url):
 u=urlparse(url)
 if u.scheme not in ('http','https') or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.query or u.fragment:raise ValueError('模型地址应为不带凭据的本地HTTP地址')
 return url.rstrip('/')

def fuse(result,answer):
 from web.services.analysis_contract import AnalysisResult,DIMENSIONS
 grades=answer.get('grades');reasons=answer.get('reasons')
 if not isinstance(grades,dict) or set(grades)!=set(DIMENSIONS) or not isinstance(reasons,dict) or any(not isinstance(reasons.get(k),str) or not reasons[k].strip() for k in DIMENSIONS):raise ValueError('模型六维评级/逐项证据不完整')
 if not isinstance(answer.get('uncertainties'),list):raise ValueError('模型缺少不确定项')
 span=answer.get('structure_span') or {};a=span.get('start_bar_id');b=span.get('end_bar_id');bars=result['score_card']['input_evidence']['dataset']['bars']
 if grades['dl_grade']=='S' and (type(a)!=int or type(b)!=int or not 0<=a<=b<len(bars) or b-a+1<90):grades={**grades,'dl_grade':'待定'}
 output={**result,'engine':'vision-rules-v1','grades':grades,'conclusion':'；'.join(reasons[k] for k in DIMENSIONS)}
 output['score_card']={**result['score_card'],'rule_grades':result['grades'],'model_review':answer,'model_judgement_verified':False,'teacher_GT_used':False}
 return AnalysisResult.model_validate(output).model_dump()

def render_clean_png(result,symbol):
 # Render a clean chart: no rule answers, manual labels, or GT exposed to model.
 import pandas as pd
 from core.types import ScoreCard
 from core.report.chart import _build_chart
 from web.services.analysis import _chart_lock
 import matplotlib.pyplot as plt
 data=result['score_card']['input_evidence']['dataset'];frame=pd.DataFrame(data['bars']).set_index('time');frame.index=pd.to_datetime(frame.index)
 card=ScoreCard(symbol=symbol,market=result['market'],data_start=frame.index[0],data_end=frame.index[-1]);stream=io.BytesIO()
 with _chart_lock:
  fig=_build_chart(frame,card,show_summary=False)
  try:fig.savefig(stream,format='png',dpi=120,bbox_inches='tight')
  finally:plt.close(fig)
 return stream.getvalue()

def analyze_two_layer(symbol,end_date,chart_dir,*,task_id=None,stage="entry_review",branch="ordinary",task_context=None,freeze_without_model=False,prepare_only=False):
 from web.services.research_live import CompletedBarRuleBackend
 from web.services.analysis_contract import AnalysisResult
 result=CompletedBarRuleBackend().analyze(symbol,end_date,chart_dir,task_context=task_context);cfg=settings()
 # Every two-layer run needs the same frozen evidence, including scheduled
 # runs while the model is disabled. A rule result cannot stand in for a joint
 # judgement. Keep freeze_without_model for compatibility with existing callers.
 png=render_clean_png(result,symbol)
 from web.services.scan_evidence import freeze_scan,fuse_scan,write_json
 public,directory=freeze_scan(result,png,chart_dir,task_id=task_id or uuid.uuid4().hex,stage=stage,branch=branch)
 if prepare_only:
  return fuse_scan(result,public,None,directory,error='visual_review_pending')
 return review_frozen(result,public,directory,png,cfg)

def review_frozen(result,public,directory,png,cfg):
 """Review exactly the saved input; called only by the persistent visual worker."""
 from web.services.scan_evidence import fuse_scan,write_json
 if cfg.get('scan_model_enabled')!='1':
  return fuse_scan(result,public,None,directory,error='model_disabled_not_evaluated')
 base=validate_local_url(cfg.get('scan_model_base_url',''));name=cfg.get('scan_model_name','').strip()
 if not name:raise ValueError('未配置本地看图模型名称')
 from web.services.scan_joint_m29.contract import sha
 schema=json.loads((Path(__file__).parent/'scan_joint_m29/model_output.schema.json').read_text())
 instruction = '只依据原始图和完整OHLCV评价，不使用教师GT或规则评级。逐字回传全部绑定字段；按给定schema返回JSON，引用b0等真实编号。区分met/not_met/not_yet/unknown；不确定不得猜。结构、统一区间、观察与实际确认区间分开，最多三根实际确认；经验和POC需真实外部证据，未知不得宣称验证。standard六维与intent五分支不能混用。' + json.dumps(schema,ensure_ascii=False,separators=(',',':'))
 from web.services.scan_model_transport import parameters,request_once
 transport=parameters(cfg)
 payload={'model':name,'messages':[{'role':'system','content':instruction},{'role':'user','content':[{'type':'text','text':json.dumps(public,ensure_ascii=False,separators=(',',':'))},{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(png).decode()}}]}],'temperature':0,'max_tokens':transport['scan_model_max_tokens'],'stream':transport['scan_model_transport_protocol']=='sse_v1'}
 if payload['stream']:payload['stream_options']={'include_usage':True}
 write_json(directory/'request.json',payload)
 write_json(directory/'request_manifest.json',{'request_sha256':sha(payload),'input_sha256':public['input_sha256'],'image_sha256':public['image_sha256'],'notification_eligible':False})
 write_json(directory/'parameters.json',{**transport,'automatic_replay':False,'quality_verified':False})
 answer,error=request_once(base+'/chat/completions',payload,directory,transport)
 return fuse_scan(result,public,answer,directory,error=error)
