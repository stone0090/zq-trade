import unittest
import numpy as np
from .lk_posthead import enrich,EXTRA
from .lk_saved_candidate import FIELDS


class PostHeadTest(unittest.TestCase):
    def data(self):
        rows=[dict(Open=x,High=x+.2,Low=x-.2,Close=x) for x in (10,10.2,9.8,9.5,9.,9.4,9.7,9.6,9.9,9.95,10.,11,12)]
        obs=dict(span=[0,10],head=4,facts={k:0. for k in FIELDS})
        return rows,obs
    def test_only_prelaunch_span_used(self):
        rows,obs=self.data();a=enrich(obs,rows,'long')
        rows[11]['Close']=1e9;rows[12]['Close']=1e9
        self.assertEqual(a,enrich(obs,rows,'long'));self.assertEqual(a['posthead_context'],[5,10])
    def test_direction_and_price_scale(self):
        rows,obs=self.data();other=[dict(Open=50-3*r['Open'],High=50-3*r['Low'],Low=50-3*r['High'],Close=50-3*r['Close']) for r in rows]
        a=enrich(obs,rows,'long');b=enrich(obs,other,'short')
        np.testing.assert_allclose([a['facts'][k] for k in EXTRA],[b['facts'][k] for k in EXTRA],atol=1e-10)
