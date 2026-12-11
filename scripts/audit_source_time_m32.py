"""Real HTTP -> actual backend -> frozen receipt -> isolated queued save/API. No model."""
import sys,json,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web import config
from web.database import init_db,get_db
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.scan_context import load
from web.services.research_live import CompletedBarRuleBackend
from web.services.vision_backend import render_clean_png
from web.services.scan_evidence import freeze_scan,fuse_scan,write_json,BINDINGS
from web.routes.scanner import router
OUT=Path('/Users/stone/Documents/Work/交易体系研究/协调/M32真实来源时间核验')
old=(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
with tempfile.TemporaryDirectory() as tmp:
 config.DB_PATH=Path(tmp)/'audit.db';config.CHARTS_DIR=OUT/'api_charts';config.LABELED_CASES_CSV=Path(tmp)/'none.csv';config.CHARTS_DIR.mkdir(exist_ok=True);init_db()
 with get_db() as c:c.execute("INSERT INTO stocks(id,symbol,market,status,monitoring_state,created_at) VALUES('m32','00700','hk','completed','enabled','2026-10-06')")
 manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
 app=FastAPI();app.include_router(router)
 try:
  with patch('web.services.scanner.get_task_manager',return_value=manager),patch.object(manager,'start'):
   with TestClient(app) as client:submitted=client.post('/api/scanner/daily');assert submitted.status_code==202
  with get_db() as c:task=dict(c.execute('SELECT * FROM analysis_tasks').fetchone());context=load(c,task['id'])
  def source_only_backend(symbol,end_date,chart_dir):
   result=CompletedBarRuleBackend().analyze(symbol,end_date,chart_dir,task_context=context)
   public,directory=freeze_scan(result,render_clean_png(result,symbol),chart_dir,task_id=task['id'],stage=context['evaluation_stage'],branch=context['branch'])
   # Explicit engineering envelope, no prediction, model HTTP or teacher grades.
   answer={k:public[k] for k in BINDINGS}
   answer.update(evidence={k:{'status':'unknown','reason':'M32 source-only engineering envelope; no model prediction','bar_ids':[]} for k in ('DL','PT','LK','SF','TY','DN')},grades={k:None for k in ('DL','PT','LK','SF','TY','DN')},segments={'structure':['b0',public['bars'][-1]['bar_id']],'squeeze':None,'momentum_observation':None,'momentum_confirmation':[]})
   write_json(directory/'engineering_envelope.json',{'scope':'not model output','answer':answer})
   return fuse_scan(result,public,answer,directory)
  manager.analyze=source_only_backend;manager.run_task(task['id'])
  with get_db() as c:
   final=dict(c.execute('SELECT * FROM analysis_tasks').fetchone())
   if final['state']!='completed':raise ValueError(final['error_message'])
   stored=json.loads(c.execute('SELECT result_json FROM scan_results').fetchone()[0]);outbox=c.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0]
  with TestClient(app) as client:
   response=client.get('/api/scanner/focus');assert response.status_code==200
   api=response.json();a=api['assessments'][0]
   assert all(a['adapter_checks'][k]=='met' for k in ('source','cutoff','closed_bars'))
   assert all(a['adapter_checks'][k]=='unknown' for k in ('risk','fundamentals','model_evidence_review','policy'))
   assert a['state']=='UNKNOWN' and a['notification_eligible'] is False and outbox==0
   assert a['scan_task_context']==context
  report={'actual_supplier_http':True,'market':'hk','symbol':'00700','rows':len(stored['score_card']['input_evidence']['dataset']['bars']),'submission_http':submitted.status_code,'query_http':response.status_code,'task':final,'context':context,'adapter_checks':a['adapter_checks'],'receipt_proof':a['adapter_evidence']['source_snapshot_verification'],'input_binding':a['input_binding'],'artifact_directory':a['joint_judgement']['artifact_directory'],'model_requests':0,'model_generation_calls':0,'engineering_envelope':'unknown-only, not a model prediction','isolated_api_publisher':'source-only adapter injected; shared actual fetch/backend/freeze/fusion/publish/API','production_db_touched':False,'outbox':outbox,'quality_verified':False,'state':a['state']}
  (OUT/'真实联网隔离API流水.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));(OUT/'实际API返回.json').write_text(json.dumps(api,ensure_ascii=False,indent=2))
  print(json.dumps(report,ensure_ascii=False))
 except Exception as ex:
  (OUT/'真实联网API失败.json').write_text(json.dumps({'error_type':type(ex).__name__,'error':str(ex),'no_model_requests':True},ensure_ascii=False,indent=2));raise
 finally:manager.shutdown();config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV=old
