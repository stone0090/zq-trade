import unittest
from copy import deepcopy
import numpy as np
from .contracts import Context
from .parent_boundary_path import measure,FEATURES


class ParentBoundaryPathTests(unittest.TestCase):
    def data(self):return dict(symbol='SYNTHETIC',bars=[dict(Open=c-.1,Close=c,High=c+.4,Low=c-.3,time=str(i)) for i,c in enumerate([100+i/3+np.sin(i) for i in range(40)])],cutoff='39')

    def test_regions_schema_endpoints_and_no_grade(self):
        ds=self.data();r=measure(Context.freeze(ds,39,'long'),(20,35));self.assertEqual(r.spans,{'preceding':[4,19],'candidate':[20,35]});self.assertEqual(tuple(r.facts['named_path']),FEATURES);self.assertEqual(len(r.facts['vector']),48);self.assertIsNone(r.grade)
        f=r.facts;self.assertAlmostEqual(f['vector'][0],(ds['bars'][4]['Close']-f['floor'])/f['width']);self.assertAlmostEqual(f['vector'][-1],(ds['bars'][35]['Close']-f['floor'])/f['width'])

    def test_affine_and_short_mirror(self):
        ds=self.data();r=measure(Context.freeze(ds,39,'long'),(20,35))
        for scale,offset,side in ((3.,17.,'long'),(-2.,1000.,'short')):
            z=deepcopy(ds)
            for b in z['bars']:
                hi,lo=b['High'],b['Low']
                for k in ('Open','Close'):b[k]=offset+scale*b[k]
                b['High']=max(offset+scale*hi,offset+scale*lo);b['Low']=min(offset+scale*hi,offset+scale*lo)
            q=measure(Context.freeze(z,39,side),(20,35));np.testing.assert_allclose(q.facts['vector'],r.facts['vector'],rtol=1e-12,atol=1e-12)

    def test_later_observed_and_future_bars_do_not_change_features(self):
        ds=self.data();r=measure(Context.freeze(ds,39,'long'),(20,35))
        for b in ds['bars'][36:]:b.update(Open=1e9,High=2e9,Low=-1e9,Close=-1e8)
        ds['bars'].append(dict(Open=0,High=1e12,Low=-1e12,Close=0,time='future'))
        q=measure(Context.freeze(ds,39,'long'),(20,35));self.assertEqual(q.facts,r.facts);self.assertEqual(q.spans,r.spans)

    def test_short_prelude_explicit_and_bad_context_rejected(self):
        ds=self.data();c=Context.freeze(ds,39,'long');r=measure(c,(6,20));self.assertEqual(r.facts['preceding_actual_bars'],6)
        for span in ((0,20),(20,25),(20,40)):
            with self.assertRaises(ValueError):measure(c,span)
        with self.assertRaises(ValueError):measure(Context.freeze(ds,39,'long',(6,20)),(6,20))


if __name__=='__main__':unittest.main()
