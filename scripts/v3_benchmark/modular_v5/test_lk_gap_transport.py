import unittest
from unittest.mock import patch
from .lk_gap_transport import motion,append,FIELD
from . import lk_gap_runtime as runtime
import v5_joint_replay as joint


class GapTransportTest(unittest.TestCase):
    def fixture(self):return [dict(Open=o,Close=c) for o,c in [(10.,11.),(13.,14.),(14.,15.),(99.,100.)]]
    def test_known_composition_preserves14_and_excludes_minimum_body(self):
        bars=self.fixture();obs=dict(span=[0,2],head=0,facts={str(i):float(i) for i in range(14)})
        r=append(obs,bars);self.assertEqual(r['gap_transport']['gap_motion'],2.);self.assertEqual(r['gap_transport']['body_motion'],2.);self.assertEqual(r['facts'][FIELD],.5);self.assertEqual(list(r['facts'].values())[:14],list(obs['facts'].values()))
    def test_mirror_and_scale_do_not_change_share(self):
        bars=self.fixture();mirror=[dict(Open=1000-7*r['Open'],Close=1000-7*r['Close']) for r in bars]
        self.assertEqual(motion(bars,1,2)['value'],motion(mirror,1,2)['value'])
    def test_future_motion_is_excluded_and_missing_input_is_not_imputed(self):
        bars=self.fixture();old=motion(bars,1,2);bars[3].update(Open=1e9,Close=-1e9);self.assertEqual(old,motion(bars,1,2));self.assertIsNone(append(None,bars))
    def test_no_motion_has_explicit_undefined_fraction_flag(self):
        r=motion([dict(Open=10.,Close=10.)]*3,1,2);self.assertEqual(r['value'],0.);self.assertFalse(r['fraction_defined'])
        with self.assertRaises(ValueError):motion(self.fixture(),0,2)
    def test_rejected_inference_restores_both_bindings(self):
        old_features=joint.case_features;old_score=joint.score_entry
        with patch.object(runtime,'original_predict',side_effect=ValueError('rejected')):
            with self.assertRaises(ValueError):runtime.predict({},None,None,None)
        self.assertIs(joint.case_features,old_features);self.assertIs(joint.score_entry,old_score)
