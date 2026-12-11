import unittest
from .contracts import Context
from .test_pt_reaction_candidates import market
from . import pt_reaction_numeric as m,pt_reaction_candidates


class TestPTReactionNumeric(unittest.TestCase):
    def test_closed_geometry_and_large_price_translation(self):
        ds=market();a=m.proposals(Context.freeze(ds,14,'long'),[0,14],14)
        for b in ds['bars']:
            for k in ('Open','High','Low','Close'):b[k]=b[k]*3+10000
        z=m.proposals(Context.freeze(ds,14,'long'),[0,14],14)
        self.assertEqual([r['pivots'] for r in a],[r['pivots'] for r in z]);self.assertEqual(a[0]['pivots'],[2,6,10])

    def test_precision_boundary_peak_is_retained(self):
        ds=market();ds['bars'][2]['High']+=1e-12
        r=m.proposals(Context.freeze(ds,14,'long'),[0,14],14)
        self.assertTrue(r);self.assertEqual(r[0]['pivots'],[2,6,10])

    def test_future_prefix_and_absent_side(self):
        ds=market();a=m.proposals(Context.freeze(ds,14,'long'),[0,14],14)
        ds['bars'].append(dict(time='future',Open=0,High=1e9,Low=-1e9,Close=0,Volume=1))
        self.assertEqual(a,m.proposals(Context.freeze(ds,14,'long'),[0,14],14));self.assertEqual(m.proposals(Context.freeze(ds,14,'short'),[0,14],14),[])

    def test_only_new_proposal_function_is_temporarily_replaced(self):
        old=pt_reaction_candidates.proposals;pool=pt_reaction_candidates.original_prepare
        with self.assertRaises(RuntimeError):
            with m.candidate_scope():
                self.assertIs(pt_reaction_candidates.original_prepare,pool);raise RuntimeError('sentinel')
        self.assertIs(pt_reaction_candidates.proposals,old)
