"""Real queued scope/backend/freeze/save/API using saved OHLCV; no model inference."""
import sys,json,hashlib,tempfile
from pathlib import Path
from unittest.mock import patch,MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web import config
from web.database import init_db,get_db
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.scan_context import load
from web.routes.scanner import router
OUT=Path('/Users/stone/Documents/Work/交易体系研究/协调/M31明确扫描任务范围')
SOURCE=Path('/Users/stone/Documents/Work/Qwen3.8-27B部署/报告与数据/2026-10-04交易体系GT对比/正式V2/cases/GT-01/ohlcv.csv')
source_sha=hashlib.sha256(SOURCE.read_bytes()).hexdigest();assert source_sha=='95d2357eca3c45634f72c4fae1cc5221f620351506fb317d02734ffc581a8ea1'
frame=pd.read_csv(SOURCE,index_col=0,parse_dates=True);assert len(frame)==300
# Replay scope is explicitly CN, but original provider timestamps remain unqualified.
frame.attrs['closed_bar_times']=[t.tz_localize('Asia/Shanghai').tz_convert('UTC').isoformat() for t in frame.index]
frame.attrs['bar_spans']=[]
meta={'source':'local_saved_unqualified_ohlcv','provider_time_label':'unknown','bar_closed':None,'original_csv_sha256':source_sha,'model_calls':0}
class OfflineSession:
 trust_env=False
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def post(self,url,*,json,timeout):
  p=__import__('json').loads(json['messages'][1]['content'][0]['text'])
  self.public=p
  from web.services.scan_evidence import BINDINGS
  answer={k:p[k] for k in BINDINGS}
  answer.update(evidence={k:{'status':'unknown','reason':'offline protocol harness; no model judgement','bar_ids':[]} for k in ('DL','PT','LK','SF','TY','DN')},segments={'structure':['b0','b299'],'squeeze':None,'momentum_observation':None,'momentum_confirmation':[]},grades={k:None for k in ('DL','PT','LK','SF','TY','DN')})
  obj={'choices':[{'message':{'content':__import__('json').dumps(answer)}}]}
  response=MagicMock(status_code=200,text=__import__('json').dumps(obj));response.json.return_value=obj;return response
stub=OfflineSession()
from datetime import datetime,timezone
class ReplayClock(datetime):
 @classmethod
 def now(cls,tz=None):
  value=datetime(2026,3,9,8,0,tzinfo=timezone.utc)
  return value.astimezone(tz) if tz else value.replace(tzinfo=None)

old=(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
with tempfile.TemporaryDirectory() as tmp:
 config.DB_PATH=Path(tmp)/'audit.db';config.CHARTS_DIR=OUT/'charts';config.LABELED_CASES_CSV=Path(tmp)/'none.csv';config.CHARTS_DIR.mkdir(exist_ok=True);init_db()
 with get_db() as c:
  c.execute("INSERT INTO stocks(id,symbol,market,status,monitoring_state,created_at) VALUES('m31','600211','cn','completed','enabled','2026-10-06')")
  for k,v in [('scan_model_enabled','1'),('scan_model_base_url','http://localhost:18083/v1'),('scan_model_name','offline-harness-no-inference')]:c.execute("INSERT OR REPLACE INTO settings VALUES(?,?,'2026-10-06')",(k,v))
 manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
 app=FastAPI();app.include_router(router)
 try:
  with patch('web.services.scanner.get_task_manager',return_value=manager),patch.object(manager,'start'):
   with TestClient(app) as client:
    submitted=client.post('/api/scanner/daily');assert submitted.status_code==202,submitted.text
  with get_db() as c:
   task=dict(c.execute('SELECT * FROM analysis_tasks').fetchone());context=load(c,task['id'])
  with patch('web.services.research_live.fetch_research_bars',return_value=(frame,meta)),patch('requests.Session',return_value=stub),patch('web.services.market_clock.datetime',ReplayClock):manager.run_task(task['id'])
  with get_db() as c:
   final=dict(c.execute('SELECT * FROM analysis_tasks').fetchone());assert final['state']=='completed',final
   stored=json.loads(c.execute('SELECT result_json FROM scan_results').fetchone()[0]);assert stored['mode']=='standard' and stored['direction']=='long'
   outbox=c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0];assert outbox==0
  with TestClient(app) as client:
   response=client.get('/api/scanner/focus');assert response.status_code==200
   api=response.json();assessment=api['assessments'][0]
   assert assessment['scan_task_context']==context
   assert assessment['input_binding']['task_id']==task['id']
   assert assessment['state']=='UNKNOWN' and assessment['notification_eligible'] is False
  public=stub.public;assert len(public['bars'])==300
  for i,row in enumerate(public['bars']):
   assert all(row[k.lower()]==float(frame.iloc[i][k]) for k in ('Open','High','Low','Close','Volume'))
  report={'scope':'isolated actual POST daily / queue / real backend / freeze / fusion / publish / GET focus; local protocol harness, no model inference',
   'source_csv':str(SOURCE),'source_csv_sha256':source_sha,'rows':300,'all_ohlcv_equal':True,'submitted':submitted.json(),'task':final,'context':context,'input_sha256':public['input_sha256'],'image_sha256':public['image_sha256'],'adapter_checks':assessment['adapter_checks'],'state':assessment['state'],'api_http':200,'outbox_count':outbox,'model_generation_calls':0,'production_db_touched':False,'quality_verified':False,'original_time_semantics_verified':False,'market_clock_replay':'2026-03-09T16:00:00+08:00; real calendar validator, historical replay only','artifact_directory':assessment['joint_judgement']['artifact_directory']}
  (OUT/'完整队列后端冻结保存API核验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
  (OUT/'实际API返回.json').write_text(json.dumps(api,ensure_ascii=False,indent=2))
  print(json.dumps(report,ensure_ascii=False))
 finally:
  manager.shutdown();config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV=old
