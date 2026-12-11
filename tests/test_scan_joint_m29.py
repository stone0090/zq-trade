import unittest,copy,json,pathlib,csv,hashlib
from web.services.scan_joint_m29.contract import freeze_input,evaluate,sha,INTENT,InputError

def fixture(stage='entry_review',mode='standard',branch='ordinary'):
 bars=[dict(bar_id=f'b{i}',source_time=f'2026-01-02T{i//60:02d}:{i%60:02d}:00',open=10.,high=12.,low=9.,close=11.,volume=1.) for i in range(104)]
 p=freeze_input(request_id='fixture',task_id='fixture-task',source='engineering_fixture',source_sha256='a'*64,bars=bars,image_sha256='b'*64,cutoff=bars[-1]['source_time'],timezone='unknown',mode=mode,direction='long',stage=stage,branch=branch,rule_version='engineering-only')
 keys=('request_id','task_id','input_sha256','image_sha256','decision_cutoff','timezone','mode','direction','evaluation_stage','branch','rule_version');a={k:p[k] for k in keys}
 names=('DL','PT','LK','SF','TY','DN') if mode=='standard' else INTENT[branch]
 a.update(evidence={k:dict(status='met',bar_ids=['b89'],reason='synthetic mechanism fixture') for k in names},segments=dict(structure=['b0','b89'],squeeze=['b86','b89'],momentum_observation=['b90','b93'],momentum_confirmation=['b91','b92','b93']))
 if mode=='standard':a['grades']={k:'A' for k in names};a['grades'].update(DL='S',SF='1st')
 checks={k:'met' for k in ['source','cutoff','closed_bars','policy','model_evidence_review','candidate_policy','risk','fundamentals']};return p,a,checks

def rehash(p,a):p['input_sha256']=sha({k:v for k,v in p.items() if k!='input_sha256'});a['input_sha256']=p['input_sha256']

class Tests(unittest.TestCase):
 def test_binding_and_mutated_input(self):
  for key in ['input_sha256','decision_cutoff','image_sha256','rule_version']:
   p,a,c=fixture();a[key]='bad';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
  p,a,c=fixture();p['bars'][0]['close']=9;self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_malformed_ids_and_segments(self):
  for val in (None,[],{}):
   p,a,c=fixture();a['segments']=val
   if val=={}:a['evidence']['DN']['bar_ids']=[{}]
   self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_future_and_missing_evidence(self):
  p,a,c=fixture();a['evidence']['PT']['bar_ids']=['b999'];self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
  a['evidence']['PT']['bar_ids']=[];self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_daily_pool_pending_and_entry_wait(self):
  for stage,expected in [('daily_pool','WATCH_CANDIDATE'),('entry_review','WAIT')]:
   p,a,c=fixture(stage);a['evidence']['TY']['status']=a['evidence']['DN']['status']='not_yet';a['segments']['squeeze']=None;a['segments']['momentum_confirmation']=[]
   self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],expected)
 def test_sf2_and_sf3_reevaluation(self):
  p,a,c=fixture();a['grades']['SF']='2nd';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'WAIT');c['release_adjustment']='met';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'ALLOW_CANDIDATE')
  a['grades']['SF']='3rd';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'WAIT')
  a['segments']['structure']=['b1','b90'];a['segments']['prior_release_end']='b0';a['current_phase']='1st';c['new_structure']='met';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'ALLOW_CANDIDATE')
 def test_observation_not_confirmation_count(self):
  p,a,c=fixture();x=evaluate(p,a,adapter_checks=c);self.assertEqual(x['facts']['observation_count'],4);self.assertEqual(x['facts']['confirmation_count'],3);self.assertEqual(x['decision'],'ALLOW_CANDIDATE')
  a['segments']['momentum_confirmation']=['b90','b91','b92','b93'];self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_exception_cannot_fixture_self_sign(self):
  for branch in ['general_DL_experience','stock_long_low_POC']:
   p,a,c=fixture(branch=branch);p['distribution']={'source_sha256':'c'*64};p['instrument_type']='stock';rehash(p,a)
   c.update(distribution='met',low_POC='met',low_volume_dominant='met',concentration_region='met',prominent_POC='met')
   reg={branch:dict(authority='independent_source_review',fixture=True,audio_verified=True,source_sha256='c'*64)}
   self.assertEqual(evaluate(p,a,adapter_checks=c,review_registry=reg)['decision'],'UNKNOWN')
 def test_poc_missing_and_intent_reaction_without_ty(self):
  p,a,c=fixture(mode='intent',branch='poc_direct_breakout');self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
  p,a,c=fixture(mode='intent',branch='key_level_pullback_reaction');a['segments']['squeeze']=None;a['segments']['momentum_confirmation']=[];self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'ALLOW_CANDIDATE');a['grades']={};self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_default_trust_unknown(self):
  p,a,c=fixture();x=evaluate(p,a);self.assertEqual(x['decision'],'UNKNOWN');self.assertFalse(x['notification_eligible']);self.assertEqual(x['teacher_GT_credit'],0)
 def test_known_veto_b_and_original_answer_preserved(self):
  p,a,c=fixture();a['grades']['LK']='B';before=copy.deepcopy(a);self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'ALLOW_CANDIDATE');self.assertEqual(a,before)
  a['evidence']['PT']['status']='not_met';x=evaluate(p,a);self.assertEqual(x['decision'],'REJECT');self.assertTrue(x['unknown'])
 def test_noncontiguous_confirmation(self):
  p,a,c=fixture();a['segments']['momentum_confirmation']=['b90','b92'];self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_ohlcv_future_or_bad_numbering(self):
  p,a,c=fixture();kw={k:p[k] for k in ['request_id','task_id','source','source_sha256','bars','image_sha256','timezone','mode','direction','branch','rule_version']};kw.update(cutoff=p['bars'][0]['source_time'],stage='entry_review')
  with self.assertRaises(InputError):freeze_input(**kw)
  kw['cutoff']=p['decision_cutoff'];kw['bars'][0]['bar_id']={}
  with self.assertRaises(InputError):freeze_input(**kw)

class AdditionalTests(unittest.TestCase):
 def test_all_five_intent_branches_remain_independent(self):
  for branch in INTENT:
   p,a,c=fixture(mode='intent',branch=branch);x=evaluate(p,a,adapter_checks=c)
   self.assertEqual(x['decision'],'UNKNOWN' if branch.startswith('poc_') else 'ALLOW_CANDIDATE')
   self.assertFalse(x['notification_eligible'])
 def test_pending_exceptions_cannot_self_attest(self):
  p,a,c=fixture();a['segments']['squeeze']=['b87','b89'];c['TY_exception']='met'
  self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_full_saved_actual_csv(self):
  from web.services.scan_joint_m29.offline import audit_full_csv
  path='/Users/stone/Documents/Work/交易体系研究/协调/M23可逆行情输入转换/派生版本manifest.json'
  if not pathlib.Path(path).exists():self.skipTest('local historical source manifest absent')
  x=audit_full_csv(path);self.assertEqual(x['full_rows'],300);self.assertTrue(x['source_hash_matches_manifest']);self.assertEqual(x['result']['decision'],'UNKNOWN');self.assertFalse(x['market_cutoff_verified'])
 def test_strict_schema_and_missing_trust(self):
  p,a,c=fixture();a['self_verified_source']='met';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
  p,a,c=fixture();a['evidence']['LK']['reason']='';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')
 def test_semantic_proof_not_only_nonempty_reason(self):
  p,a,c=fixture();c.pop('model_evidence_review');self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')

class ActualInvalidGradeTests(unittest.TestCase):
 def test_actual_invalid_grade_probes(self):
  for dim,value in [('SF','unsupported_phase'),('LK','banana'),('DL','A')]:
   p,a,c=fixture();a['grades'][dim]=value;original=copy.deepcopy(a);x=evaluate(p,a,adapter_checks=c)
   self.assertEqual(x['decision'],'UNKNOWN');self.assertEqual(x['original_answer'],original);self.assertTrue(x['issues'])
 def test_current_phase_invalid(self):
  p,a,c=fixture();a['current_phase']='unsupported_phase';self.assertEqual(evaluate(p,a,adapter_checks=c)['decision'],'UNKNOWN')

if __name__=='__main__':unittest.main()
