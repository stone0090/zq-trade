import unittest
import numpy as np
from .clock_outside_run import prior_outside_run,enrich


class PriorOutsideRunTest(unittest.TestCase):
    def test_stops_at_last_inside_close_and_excludes_current(self):
        d={'bars':[{'Close':c} for c in [9.,10.,11.,10.5,7.]]}
        self.assertEqual(prior_outside_run(d,(4,'long',10.,2.)),3)
        self.assertEqual(prior_outside_run(d,(1,'long',10.,2.)),0)
    def test_exact_touch_is_counted_and_mirror_and_scale_match(self):
        d={'bars':[{'Close':c} for c in [9.,10.,11.,10.5,7.]]}
        mirrored={'bars':[{'Close':30.-r['Close']} for r in d['bars']]}
        scaled={'bars':[{'Close':r['Close']*7} for r in d['bars']]}
        self.assertEqual(prior_outside_run(d,(4,'long',10.,2.)),prior_outside_run(mirrored,(4,'short',20.,2.)))
        self.assertEqual(prior_outside_run(d,(4,'long',10.,2.)),prior_outside_run(scaled,(4,'long',70.,14.)))
    def test_future_bars_do_not_enter_the_fact(self):
        d={'bars':[{'Close':c} for c in [9.,10.,11.,10.5,7.]]};coord=(3,'long',10.,2.)
        self.assertEqual(prior_outside_run(d,coord),prior_outside_run({'bars':d['bars'][:4]},coord))
        d['bars'][4]['Close']=999.;self.assertEqual(prior_outside_run(d,coord),2)
    def test_schema_preserves_all_original_columns(self):
        d={'bars':[{'Close':9.},{'Close':10.}]};X=np.zeros((1,16));z=enrich(d,[(1,'long',10.,2.)],X)
        np.testing.assert_array_equal(z[:,:16],X);self.assertEqual(z.shape,(1,17))
        with self.assertRaises(ValueError):enrich(d,[],X)
