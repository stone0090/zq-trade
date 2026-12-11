import unittest,json
from web.services.scan_event_extraction import parse,annotation,VERSION,Proposal
from m35_fixture import fixture
class Tests(unittest.TestCase):
 def setUp(self):
  self.public={'source_input_sha256':'a'*64,'image_sha256':'b'*64,'bars':fixture()['bars']}
  self.event={'kind':'structure','start_bar_id':'b0','end_bar_id':'b90','status':'candidate','visual_reason':'local hypothesis','rule_ref':'M36-DL'}
  self.candidate={'mode':'intent','direction':'short','branch':'key_level_breakout','key_level':[10,11],'visual_reason':'hypothesis only','events':[self.event],'unknowns':['quality unknown']}
  self.proposal={'version':VERSION,'source_input_sha256':'a'*64,'image_sha256':'b'*64,'chart_observation':'raw image observation','candidates':[self.candidate],'missing_evidence':['POC unknown']}
 def test_source_binding_and_raw_candidate_translated_without_inventing_events(self):
  p=parse(json.dumps(self.proposal),self.public);a,pending=annotation(p['candidates'][0],self.public)
  self.assertEqual(a['events'],{'structure':[0,90]});self.assertEqual(a['origin'],'local_model_event_proposal_m36_not_GT');self.assertEqual(pending,[])
 def test_wrong_sha_extra_grade_and_branch_mode_rejected(self):
  for change in (lambda p:p.update(source_input_sha256='c'*64),lambda p:p.update(grades={'DL':'S'}),lambda p:p['candidates'][0].update(mode='standard')):
   p=json.loads(json.dumps(self.proposal));change(p)
   with self.assertRaises(ValueError):parse(json.dumps(p),self.public)
 def test_truncated_json_and_code_fence_are_not_repaired(self):
  raw=json.dumps(self.proposal)
  for text in (raw[:-2],'```json\n'+raw+'\n```'):
   with self.assertRaises(ValueError):parse(text,self.public)
 def test_duplicate_fields_and_NaN_not_silently_normalized(self):
  for raw in ('{"version":"x","version":"y"}',json.dumps(self.proposal).replace('[10, 11]','[NaN, 11]')):
   with self.assertRaises(ValueError):parse(raw,self.public)
 def test_missing_ids_remain_unknown_and_bad_ids_are_not_clamped(self):
  c=json.loads(json.dumps(self.candidate));c['events'][0].update(start_bar_id=None,end_bar_id=None,status='unknown')
  a,pending=annotation(c,self.public);self.assertEqual(a['events'],{});self.assertEqual(len(pending),1)
  c['events'][0].update(start_bar_id='b2999',end_bar_id='b3000',status='candidate')
  with self.assertRaises(ValueError):annotation(c,self.public)
 def test_three_test_ranges_kept_separate_and_duplicate_non_test_rejected(self):
  c=json.loads(json.dumps(self.candidate));c['events']=[self.event|{'kind':'test','start_bar_id':a,'end_bar_id':b} for a,b in [('b0','b1'),('b4','b5'),('b8','b9')]]
  a,_=annotation(c,self.public);self.assertEqual(a['events']['tests'],[[0,1],[4,5],[8,9]])
  c['events']=[self.event,self.event]
  with self.assertRaises(ValueError):annotation(c,self.public)

 def test_original_schema_numeric_strings_are_not_coerced(self):
  value=json.loads(json.dumps(self.proposal));value['candidates'][0]['key_level']=['10','11']
  with self.assertRaises(ValueError):parse(json.dumps(value),self.public)
 def test_unknown_rule_reference_rejected_and_candidate_status_preserved(self):
  value=json.loads(json.dumps(self.proposal));value['candidates'][0]['events'][0]['rule_ref']='invented teacher rule'
  with self.assertRaises(ValueError):parse(json.dumps(value),self.public,rule_refs={'M36-DL'})
  parsed=parse(json.dumps(self.proposal),self.public,rule_refs={'M36-DL'})
  self.assertEqual(parsed['candidates'][0]['events'][0]['status'],'candidate')

 def test_exact_frozen_schema_validated_without_type_coercion(self):
  schema=Proposal.model_json_schema();parse(json.dumps(self.proposal),self.public,output_schema=schema,rule_refs={'M36-DL'})
  value=json.loads(json.dumps(self.proposal));value['candidates'][0]['key_level']=['10','11']
  with self.assertRaises(ValueError):parse(json.dumps(value),self.public,output_schema=schema,rule_refs={'M36-DL'})
  schema['additionalProperties']=True
  with self.assertRaises(ValueError):parse(json.dumps(self.proposal),self.public,output_schema=schema)

from test_workflow_fixes import WorkflowFixture
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web import config
from web.database import get_db
from web.routes.shadow_scans import router
from web.services.scan_event_extraction import freeze_record
class RecordAPITests(WorkflowFixture,unittest.TestCase):
 def test_read_only_api_validates_saved_record_hash(self):
  with get_db() as c:freeze_record(c,'one',{'actual_requests':1,'proposal':None,'quality_verified':False})
  app=FastAPI();app.include_router(router)
  with patch.object(config,'INTENT_RESEARCH_ENABLED',True),TestClient(app) as client:
   result=client.get('/api/research/event-extractions/one');self.assertEqual(result.status_code,200);self.assertFalse(result.json()['quality_verified'])
   with get_db() as c:c.execute("UPDATE research_event_extractions SET record_json='{}' WHERE id='one'")
   self.assertEqual(client.get('/api/research/event-extractions/one').status_code,409)
   self.assertEqual(client.get('/api/research/event-extractions/missing').status_code,404)
