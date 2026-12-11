import unittest
from .contracts import Context
from .test_clock_band_center_candidates import dataset
from . import clock_band_relative_layer as m,clock_reaction_price_tie,pt_reaction_numeric


class TestClockBandRelativeLayer(unittest.TestCase):
    def test_lower_current_triple_can_be_below_old_parent_quartile(self):
        ds=dataset();prefix=[dict(time=str(-i-1),Open=13.88,High=14,Low=13.79,Close=13.9,Volume=1) for i in range(30)];ds['bars']=prefix+ds['bars'];ds['cutoff']=ds['bars'][-1]['time'];ctx=Context.freeze(ds,45,'long');parent=[0,44]
        self.assertEqual(m.peak_proposals(ctx,parent,45),[]);self.assertEqual(m.midpoint_proposals(ctx,parent,45),[])
        result=m.proposals(ctx,parent,45,'midpoint');self.assertTrue(any(r['pivots']==[32,36,40] for r in result));self.assertTrue(all(p<45 for r in result for p in r['pivots']))

    def test_wrong_factor_rejected(self):
        with self.assertRaises(ValueError):m.proposals(Context.freeze(dataset(),15,'long'),[0,14],15,'unknown')

    def test_scope_restores_clock_and_keeps_rating_pool(self):
        old=clock_reaction_price_tie.proposals;pt=pt_reaction_numeric.proposals
        with self.assertRaises(RuntimeError):
            with m.candidate_scope('peak'):
                self.assertIs(pt_reaction_numeric.proposals,pt);raise RuntimeError('sentinel')
        self.assertIs(clock_reaction_price_tie.proposals,old)
