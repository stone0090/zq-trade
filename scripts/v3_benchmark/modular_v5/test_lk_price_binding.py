import unittest
import numpy as np
from .lk_price_binding import bind,choose,FIELDS


class PriceBindingTest(unittest.TestCase):
    def rows(self):return [dict(Open=9.+i*.03,High=9.2+i*.03,Low=8.8+i*.03,Close=9.1+i*.03) for i in range(50)]
    def test_mirror_and_scale(self):
        rows=self.rows();obs=dict(span=[3,35],facts={})
        a=bind(obs,rows,'long',dict(band=[10.,10.1]))
        mirror=[dict(Open=50-3*r['Open'],Close=50-3*r['Close'],High=50-3*r['Low'],Low=50-3*r['High']) for r in rows]
        b=bind(obs,mirror,'short',dict(band=[19.7,20.]))
        np.testing.assert_allclose([a['facts'][k] for k in FIELDS],[b['facts'][k] for k in FIELDS],atol=1e-10)
    def test_no_launch_or_later_bar_enters_body_window(self):
        rows=self.rows();obs=dict(span=[3,35],facts={});price=dict(band=[10.,10.1]);a=bind(obs,rows,'long',price)
        for r in rows[36:]:r.update(Open=1e6,Close=1e6)
        self.assertEqual(a,bind(obs,rows,'long',price))
    def test_missing_band_explicitly_flagged(self):
        r=bind(dict(span=[0,35],facts={}),self.rows(),'long',None)
        self.assertEqual(r['facts']['pt_context_present'],0.)
        self.assertIsNone(r['price_band'])
    def test_missing_price_uses_only_prior_facts(self):
        class Reject:
            def predict_proba(self,rows):raise AssertionError('Missing price reached21-fact head')
        class Prior:
            classes_=np.asarray(['A','B'])
            def predict_proba(self,rows):
                np.testing.assert_array_equal(rows,[[1.,2.]])
                return np.asarray([[.8,.2]])
        obs=bind(dict(span=[0,35],facts={'a':1.,'b':2.}),self.rows(),'long',None)
        self.assertEqual(choose(Reject(),Prior(),obs,'B'),'A')
        self.assertEqual(choose(Reject(),Prior(),None,'B'),'B')
