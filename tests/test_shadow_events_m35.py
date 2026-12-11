"""Event chain facts and actual API failure coverage; synthetic, never teacher GT."""
import unittest,json,copy
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web.routes.shadow_scans import router
from web.services import shadow_scans as service
from web.services.scan_joint_m35.geometry import validate,mirror,BRANCH_EVENTS
from web.services.scan_joint_m35.contract import INTENT
from web.services.scan_joint_m29.contract import INTENT as LEGACY
from web.database import get_db
from test_workflow_fixes import WorkflowFixture
import test_shadow_input_v2 as v2_fixture
from m35_fixture import fixture,changed

class GeometryTests(unittest.TestCase):
 def test_all_modes_branches_and_supported_directions(self):
  for mode,branch in BRANCH_EVENTS:
   p=fixture(mode,branch)
   with self.subTest(mode=mode,branch=branch):
    a=validate(p);self.assertEqual(a['code_validation'],'met',a)
    self.assertEqual(a['key_location_qualification'],'unknown');self.assertEqual(a['semantic_decision'],'UNKNOWN')
    if branch=='stock_long_low_POC':self.assertEqual(validate(mirror(p))['code_validation'],'not_met');continue
    b=validate(mirror(p));self.assertEqual(b['code_validation'],'met',b)
    for k,v in a['facts'].items():
     if k.endswith('_directional_close_margin') or k=='reaction_directional_change':self.assertAlmostEqual(v,b['facts'][k])
    self.assertFalse(a['notification_eligible']);self.assertFalse(a['quality_verified'])
 def test_successor_contract_corrects_pullback_and_POC_without_mutating_legacy(self):
  for b in ('key_level_pullback_breakout','key_level_pullback_reaction'):
   self.assertIn('at_least_three_tests_with_reaction',INTENT[b]);self.assertNotIn('at_least_three_tests_with_reaction',LEGACY[b])
  for b in ('poc_direct_breakout','poc_reliance_breakout'):self.assertIn('key_location_qualification',INTENT[b])
 def test_reaction_has_no_forced_TY_and_POC_no_forced_three_tests(self):
  a=validate(fixture(branch='key_level_pullback_reaction'));self.assertNotIn('squeeze_count',a['facts']);self.assertIn('forceful_reaction_semantics',a['semantic_pending'])
  for b in ('poc_direct_breakout','poc_reliance_breakout'):
   a=validate(fixture(branch=b));self.assertNotIn('test_count',a['facts']);self.assertIn('common_key_location_PT_semantic_review',a['semantic_pending'])
 def test_wrong_order_duplicate_or_future_reference_is_annotation_failure(self):
  for mutation in (lambda p:p['events'].update({'return':[99,99]}),lambda p:p['events'].update(tests=[[0,1],[0,1],[8,9]]),lambda p:p['events'].update(reaction=[999,999])):
   a=validate(changed(fixture(branch='key_level_pullback_reaction'),mutation));self.assertEqual(a['code_validation'],'not_met');self.assertEqual(a['semantic_decision'],'UNKNOWN')
 def test_missing_event_level_or_rule_source_stays_unknown(self):
  for mutation in (lambda p:p['events'].pop('tests'),lambda p:p.update(level=None),lambda p:p.update(rule_refs={})):
   a=validate(changed(fixture(),mutation));self.assertEqual(a['code_validation'],'unknown');self.assertFalse(a['notification_eligible'])
 def test_event_bars_after_cutoff_rejected(self):
  a=validate(changed(fixture(),lambda p:p.update(cutoff=p['bars'][100]['source_time'])));self.assertEqual(a['code_validation'],'not_met')
 def test_common_test_chain_before_breakout_and_independence(self):
  a=validate(fixture(branch='key_level_pullback_breakout'));self.assertEqual(a['facts']['test_count'],3)
  a=validate(changed(fixture(branch='key_level_pullback_breakout'),lambda p:p['events'].update(tests=[[0,1],[4,5],[105,106]])));self.assertEqual(a['code_validation'],'not_met')
 def test_standard_counts_release_phase_and_PT_exception_boundary(self):
  p=fixture('standard','ordinary');a=validate(p);self.assertEqual(a['facts']['structure_count'],110);self.assertEqual(a['facts']['confirmation_count'],3)
  p=changed(p,lambda p:(p.update(release_phase='3rd'),p['events'].update(prior_release=[50,60])));a=validate(p);self.assertEqual(a['code_validation'],'met');self.assertFalse(a['facts']['new_structure_after_release'])
  a=validate(changed(fixture('standard','stock_long_low_POC'),lambda p:p['events'].pop('tests')));self.assertEqual(a['code_validation'],'unknown')

class APITests(WorkflowFixture,unittest.TestCase):
 setUp=v2_fixture.V2Tests.setUp
 tearDown=v2_fixture.V2Tests.tearDown
 result=v2_fixture.V2Tests.result
 submit=v2_fixture.V2Tests.submit
 rows=v2_fixture.V2Tests.rows
 def prepare(self):
  p=fixture(branch='key_level_pullback_reaction');self.dataset={'symbol':'TEST','market':'us','period':'1h','cutoff':p['cutoff'],'bars':[{'id':i,'time':b['source_time'],**{out:b[src] for out,src in [('Open','open'),('High','high'),('Low','low'),('Close','close'),('Volume','volume')]}} for i,b in enumerate(p['bars'])]}
  parent=self.submit(modes=('standard','intent'),directions=('long',));r=self.rows('scan_results',"strategy_mode='standard'")[0]
  evidence={k:p[k] for k in ('mode','direction','branch','instrument_type','origin','level','events','rule_refs')};evidence['source_input_sha256']=service.digest(self.dataset)
  body={'key':'events','stock_id':'s','strategy_modes':['intent'],'directions':['long'],'setup_episode_id':'new-events','parent_result_id':r['id'],'branch':p['branch'],'event_evidence_by_direction':{'long':evidence}}
  app=FastAPI();app.include_router(router);return body,app
 def test_actual_api_cases_valid_bad_order_duplicate_future_missing(self):
  body,app=self.prepare();before=self.stock()
  cases=[('valid',None,'met'),('order',lambda e:e['events'].update({'return':[99,99]}),'not_met'),('duplicate',lambda e:e['events'].update(tests=[[0,1],[0,1],[8,9]]),'not_met'),('future',lambda e:e['events'].update(reaction=[999,999]),'not_met'),('missing',lambda e:e['events'].pop('tests'),'unknown'),('rules',lambda e:e.update(rule_refs={}), 'unknown'),('level',lambda e:e.pop('level'),'unknown')]
  with TestClient(app) as client:
   for name,mutate,expected in cases:
    value=copy.deepcopy(body);value['key']=name
    if mutate:mutate(value['event_evidence_by_direction']['long'])
    response=client.post('/api/research/scans',json=value);self.assertEqual(response.status_code,202,response.text);task=response.json()['tasks'][0]
    r=self.rows('scan_results',"task_id='"+task['id']+"'")[0];out=json.loads(r['result_json']);chain=out['observations']['event_chain']
    self.assertEqual(chain['code_validation'],expected,(name,chain));self.assertEqual(chain['semantic_decision'],'UNKNOWN');self.assertFalse(out['decision']['alert']['eligible'])
    self.assertEqual(out['classification'],'research_candidate' if expected=='met' else 'research_review')
    self.assertEqual(client.get('/api/research/scan-tasks/'+task['id']+'/input').status_code,200)
  self.assertEqual(self.stock(),before)
  self.assertEqual(len(self.rows('notification_outbox')),1) # pre-existing standard blocked row only
 def test_standard_parent_events_are_separate_and_do_not_change_parent_grades(self):
  body,app=self.prepare();standard=fixture('standard','ordinary')
  body['parent_event_evidence']={k:standard[k] for k in ('mode','direction','branch','instrument_type','origin','level','events','rule_refs')}
  body['parent_event_evidence']['source_input_sha256']=service.digest(self.dataset)
  parent=self.rows('scan_results',"strategy_mode='standard'")[0]
  with TestClient(app) as c:response=c.post('/api/research/scans',json=body)
  self.assertEqual(response.status_code,202,response.text);tid=response.json()['tasks'][0]['id']
  result=json.loads(self.rows('scan_results',"task_id='"+tid+"'")[0]['result_json'])
  chain=result['observations']['parent_standard_event_chain'];self.assertEqual(chain['code_validation'],'met');self.assertEqual(chain['facts']['confirmation_count'],3)
  self.assertEqual(chain['semantic_decision'],'UNKNOWN');self.assertFalse(chain['parent_decision_altered'])
  self.assertEqual(self.rows('scan_results',"strategy_mode='standard'")[0],parent)
 def test_mismatched_source_or_direction_never_freezes(self):
  body,app=self.prepare()
  with TestClient(app) as c:
   for k,v in [('direction','short'),('source_input_sha256','0'*64)]:
    value=copy.deepcopy(body);value['key']=k;value['event_evidence_by_direction']['long'][k]=v
    response=c.post('/api/research/scans',json=value);self.assertEqual(response.status_code,422)
 def test_cancelled_event_task_does_not_publish(self):
  body,app=self.prepare()
  with patch.object(service,'run_dispatch'),TestClient(app) as c:r=c.post('/api/research/scans',json=body).json()
  tid=r['tasks'][0]['id'];before=len(self.rows('scan_results'))
  with get_db() as c:c.execute("UPDATE research_scan_tasks SET state='cancelled' WHERE id=?",(tid,))
  service.run_dispatch(r['id']);self.assertEqual(len(self.rows('scan_results')),before);self.assertEqual(self.rows('research_scan_tasks',"id='"+tid+"'")[0]['state'],'cancelled')
