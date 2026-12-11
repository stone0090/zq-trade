import unittest
import numpy as np
from .contracts import Context
from .lk import measure, FEATURES


class LKTest(unittest.TestCase):
    def dataset(self):
        values=[10, 10.2, 10, 9.8, 9, 9.2, 9.5, 10, 10.1, 10.2, 10.15, 10.2]
        return dict(symbol='TEST',bars=[dict(time=str(i),Open=x-.03,Close=x,
                    High=x+.1,Low=x-.1) for i,x in enumerate(values)])

    def test_mirror_and_affine_invariance(self):
        ds=self.dataset(); a=measure(Context.freeze(ds,11,'long',(0,10),11))
        for side,scale in [('long',4.),('short',-4.)]:
            other={**ds,'bars':[{**b, 'Open':50+scale*b['Open'],
                  'Close':50+scale*b['Close'], 'High':50+scale*b['High' if scale>0 else 'Low'],
                  'Low':50+scale*b['Low' if scale>0 else 'High']} for b in ds['bars']]}
            b=measure(Context.freeze(other,11,side,(0,10),11))
            np.testing.assert_allclose(a.facts['vector'],b.facts['vector'],atol=1e-10)
            self.assertEqual(a.spans,b.spans)

    def test_launch_and_future_excluded(self):
        ds=self.dataset(); a=measure(Context.freeze(ds,11,'long',(0,10),11))
        ds['bars'][11].update(Open=10000,Close=10000)
        b=measure(Context.freeze(ds,11,'long',(0,10),11))
        self.assertEqual(a.facts,b.facts)
        self.assertEqual(a.spans['late_temporal_block'],[8,10])
        self.assertIsNone(a.grade)

    def test_missing_parent_is_not_grade_or_shoulder_claim(self):
        a=measure(Context.freeze(self.dataset(),11,'long'))
        self.assertEqual(a.status,'missing_evidence')
        self.assertEqual(a.facts['vector'],[0.]*len(FEATURES))
        self.assertFalse(any('shoulder' in k for k in a.spans))
