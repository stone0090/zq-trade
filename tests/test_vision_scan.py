import unittest,copy
from web.services.vision_backend import fuse,validate_local_url
class VisionScanTests(unittest.TestCase):
 def inputs(self):
  grades=dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),('S','A','A','1st','A','A')))
  r={'grades':grades,'score_card':{'input_evidence':{'dataset':{'bars':[{'id':i} for i in range(300)]}}},'market':'hk','last_price':100,'last_data_time':'2026-10-06T10:30:00+08:00'}
  a={'grades':dict(grades),'reasons':{k:'显式工程模型协议样本，不是交易真值' for k in grades},'structure_span':{'start_bar_id':0,'end_bar_id':89},'uncertainties':['基本面、POC和交易计划尚未核验']};return r,a
 def test_insufficient_or_invalid_structure_cannot_promote_DL(self):
  for span in ({'start_bar_id':0,'end_bar_id':88},{'start_bar_id':True,'end_bar_id':99},{'start_bar_id':0,'end_bar_id':999},{}):
   r,a=self.inputs();a['structure_span']=span;out=fuse(r,a);self.assertEqual(out['grades']['dl_grade'],'待定');self.assertFalse(out['decision']['alert']['eligible'])
 def test_model_evidence_not_teacher_GT_or_verified_accuracy(self):
  r,a=self.inputs();out=fuse(r,a);self.assertFalse(out['score_card']['teacher_GT_used']);self.assertFalse(out['score_card']['model_judgement_verified']);self.assertEqual(out['score_card']['rule_grades'],r['grades'])
 def test_malformed_grades_and_reasons_rejected(self):
  for key in ('grades','reasons','uncertainties'):
   r,a=self.inputs();del a[key]
   with self.assertRaises(ValueError):fuse(r,a)
  r,a=self.inputs();a['grades']['dn_grade']='A+'
  with self.assertRaises(ValueError):fuse(r,a)
 def test_only_explicit_local_model_endpoint(self):
  self.assertEqual(validate_local_url('http://127.0.0.1:8080/v1/'),'http://127.0.0.1:8080/v1')
  for u in ('https://external.example/v1','http://user:password@localhost/v1','http://localhost/v1?key=secret','file:///tmp/model'):
   with self.assertRaises(ValueError):validate_local_url(u)
