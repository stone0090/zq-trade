"""Scope comes from the actual queued configuration, not inserted result fields."""
import unittest,json
from unittest.mock import patch
from tests.test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.scan_context import load,PROFILE
from web.services.runtime_settings import save

class ContextTests(WorkflowFixture,unittest.TestCase):
 def setUp(self):
  super().setUp();self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV)
  with get_db() as c:
   c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
   c.execute("INSERT INTO scan_run_layers VALUES('run','daily','2026-10-06')")
 def tearDown(self):
  self.manager.shutdown();super().tearDown()
 def test_context_is_frozen_from_real_settings_and_does_not_drift(self):
  batch=self.manager.submit(['s'],purpose='scan',scan_run_id='run',start_worker=False);task=batch['task_ids'][0]
  with get_db() as c:
   ctx=load(c,task);self.assertEqual((ctx['mode'],ctx['direction'],ctx['branch']),('standard','long','ordinary'))
   c.execute("UPDATE settings SET value='unsupported-short' WHERE key='scan_strategy_profile'")
   self.assertEqual(load(c,task),ctx)
 def test_unsupported_configuration_rolls_back_queue(self):
  with get_db() as c:c.execute("UPDATE settings SET value='intent-short' WHERE key='scan_strategy_profile'")
  with self.assertRaises(ValueError):self.manager.submit(['s'],purpose='scan',scan_run_id='run',start_worker=False)
  with get_db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM analysis_tasks').fetchone()[0],0)
 def test_setting_rejects_unimplemented_scope(self):
  for profile in ('standard-short-ordinary','intent-long-key_level_breakout',''):
   with get_db() as c:
    with self.assertRaises(ValueError):save(c,[('scan_strategy_profile',profile)])
 def test_worker_dispatch_uses_saved_context(self):
  task=self.manager.submit(['s'],purpose='scan',scan_run_id='run',start_worker=False)['task_ids'][0]
  with patch('web.services.vision_backend.analyze_two_layer',side_effect=ValueError('intentional engineering interruption')) as backend:
   self.manager.run_task(task)
  kwargs=backend.call_args.kwargs
  self.assertEqual(kwargs['task_context']['task_id'],task);self.assertEqual(kwargs['stage'],'daily_pool');self.assertEqual(kwargs['branch'],'ordinary')
 def test_bound_clock_evidence_does_not_approve_source_risk_or_quality(self):
  from tests.test_scan_evidence_m30 import EvidenceTests
  from web.services.scan_evidence import freeze_scan,adapter_evidence
  from web.services.scan_joint_m29.contract import sha
  r=EvidenceTests().result();d=r['score_card']['input_evidence']['dataset']
  d.update(timezone='America/New_York',bar_time_convention='completed_bar_end_exchange_local')
  r['score_card']['input_evidence']['sha256']=sha(d)
  p,path=freeze_scan(r,b'engineering-placeholder',self.tmp.name,task_id='clock-test',stage='daily_pool',branch='ordinary')
  checks,proof=adapter_evidence(r,p)
  self.assertEqual(checks['cutoff'],'unknown');self.assertEqual(proof['recorded_row_cutoff_consistency'],'met')
  r['score_card']['market_data_provenance']={'source':'Yahoo v8 60m start-labeled','provider_time_label':'start','bar_closed':True}
  checks,proof=adapter_evidence(r,p);self.assertEqual(checks['cutoff'],'met')
  for key in ('source','risk','closed_bars','model_evidence_review'):self.assertEqual(checks[key],'unknown')
 def test_scope_api_is_explicit_and_does_not_start_any_worker(self):
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  from web.routes.scanner import router
  app=FastAPI();app.include_router(router)
  with TestClient(app) as client:r=client.get('/api/scanner/scope')
  self.assertEqual(r.status_code,200);self.assertTrue(r.json()['configuration_supported'])
  self.assertIn('short',r.json()['pending']);self.assertFalse(r.json()['notification_eligible'])
