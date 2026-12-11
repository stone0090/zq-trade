import unittest
import numpy as np
from .contracts import Context
from .dl_reaction import measure


class DLReactionTest(unittest.TestCase):
    def dataset(self):
        close=[10+.5*np.sin(i/3) for i in range(182)]
        return dict(symbol='TEST',bars=[dict(time=str(i),Open=x-.02,Close=x,High=x+.2,Low=x-.2) for i,x in enumerate(close)])

    def test_mirror_and_price_scale(self):
        ds=self.dataset();a=measure(Context.freeze(ds,180,'long',launch=180),179)
        ds2={**ds,'bars':[{**b,'Open':50-2*b['Open'],'Close':50-2*b['Close'],
            'High':50-2*b['Low'],'Low':50-2*b['High']} for b in ds['bars']]}
        b=measure(Context.freeze(ds2,180,'short',launch=180),179)
        np.testing.assert_allclose(a.facts['vector'],b.facts['vector'],atol=1e-10)
        self.assertEqual(a.facts['completed'],b.facts['completed'])

    def test_launch_excluded_and_no_independence_claim(self):
        ds=self.dataset();a=measure(Context.freeze(ds,180,'long',launch=180),179)
        ds['bars'][180].update(Open=1e6,High=1e6,Close=1e6)
        b=measure(Context.freeze(ds,180,'long',launch=180),179)
        self.assertEqual(a.facts,b.facts);self.assertFalse(a.facts['independence_verified'])
        self.assertIsNone(a.grade)
        with self.assertRaises(ValueError):measure(Context.freeze(ds,180,'long',launch=180),180)
