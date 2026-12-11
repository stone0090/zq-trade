import unittest
from copy import deepcopy
import numpy as np
from .contracts import Context
from .clock_body_sum import assess,append


class ClockBodyTests(unittest.TestCase):
    def inputs(self):
        ds=dict(bars=[dict(time=str(i),Open=10.,High=11.,Low=9.,Close=10.) for i in range(60)],cutoff='59')
        ds['bars'][57].update(Open=10.5,Close=10.8);ds['bars'][58].update(Open=10.9,Close=10.7);ds['bars'][59].update(Open=10.8,Close=11.,High=11.1)
        return ds

    def test_signed_bodies_gap_separation_and_closed_span(self):
        ds=self.inputs();r=assess(Context.freeze(ds,59,'long'))
        np.testing.assert_allclose(r.facts['bodies'],[.3,-.2,.2]);np.testing.assert_allclose(r.facts['gaps'],[.5,.1,.1]);self.assertAlmostEqual(r.facts['value'],.15)
        self.assertEqual(r.spans['bodies'],[57,59]);self.assertEqual(r.status,'measured');self.assertIsNone(r.grade);self.assertFalse(r.facts['launch_certified'])
        bad=deepcopy(ds);bad['bars'].append(dict(ds['bars'][-1]))
        with self.assertRaises(ValueError):assess(Context(bad,59,'long'))
        with self.assertRaises(ValueError):assess(Context.freeze(ds,59,'long',parent=(0,58)))

    def test_affine_mirror_and_future_invariance(self):
        ds=self.inputs();a=assess(Context.freeze(ds,59,'long'));shift=deepcopy(ds)
        for b in shift['bars']:
            for key in ('Open','High','Low','Close'):b[key]=b[key]*7+300
        self.assertAlmostEqual(assess(Context.freeze(shift,59,'long')).facts['value'],a.facts['value'])
        mirror=deepcopy(ds)
        for b in mirror['bars']:
            o,h,l,c=[b[k] for k in ('Open','High','Low','Close')];b.update(Open=50-o,High=50-l,Low=50-h,Close=50-c)
        self.assertAlmostEqual(assess(Context.freeze(mirror,59,'short')).facts['value'],a.facts['value'])
        future=deepcopy(ds);future['bars'].append(dict(time='60',Open=500,High=600,Low=400,Close=550));future['cutoff']='60'
        self.assertEqual(assess(Context.freeze(future,59,'long')),a)

    def test_old17_values_and_missingness_retained(self):
        X=np.zeros((2,17));X[0,-1]=np.nan;original=X.copy();Y=append(X,[.2,-.1])
        np.testing.assert_array_equal(Y[:,:17],original);np.testing.assert_array_equal(X,original);self.assertEqual(Y.shape,(2,18))
        with self.assertRaises(ValueError):append(X,[np.nan,1])


if __name__=='__main__':unittest.main()
