import unittest
from unittest.mock import patch
from .contracts import Context
from . import clock_band_center_candidates as m,clock_reaction_price_tie,pt_reaction_numeric


def dataset():
    highs=[9.8,9.8,11,9.8,9.8,9.8,11.02,9.8,9.8,9.8,11.15,9.8,9.8,9.8,9.8,11.4]
    bars=[dict(time=str(i),Open=h-.12,High=h,Low=h-.21,Close=h-.1,Volume=1) for i,h in enumerate(highs)]
    return dict(symbol='synthetic',period='1h',timezone='UTC',bars=bars,cutoff=bars[-1]['time'])


class TestClockBandCenterCandidates(unittest.TestCase):
    def test_feasible_triple_missing_from_peak_anchors(self):
        c=Context.freeze(dataset(),15,'long');old=m.original_proposals(c,[0,14],15);new=m.proposals(c,[0,14],15)
        self.assertEqual(old,[]);self.assertTrue(new);self.assertEqual(new[0]['pivots'],[2,6,10]);self.assertTrue(11.045<=new[0]['center']<=11.105)

    def test_original_prefix_preserved(self):
        c=Context.freeze(dataset(),15,'long');original=dict(center=99,band=[98,100],pivots=[0,1,3])
        with patch.object(m,'original_proposals',return_value=[original]):r=m.proposals(c,[0,14],15)
        self.assertIs(r[0],original)

    def test_already_represented_triple_not_duplicated(self):
        c=Context.freeze(dataset(),15,'long');original=dict(center=11.08,band=[10.975,11.185],pivots=[2,6,10])
        with patch.object(m,'original_proposals',return_value=[original]):r=m.proposals(c,[0,14],15)
        self.assertEqual(r,[original])

    def test_positive_affine_and_future_prefix(self):
        ds=dataset();a=m.proposals(Context.freeze(ds,15,'long'),[0,14],15)
        for b in ds['bars']:
            for k in ('Open','High','Low','Close'):b[k]=3*b[k]+7
        z=m.proposals(Context.freeze(ds,15,'long'),[0,14],15);self.assertEqual([r['pivots'] for r in a],[r['pivots'] for r in z])
        ds['bars'].append(dict(time='future',Open=0,High=1e8,Low=-1e8,Close=0,Volume=1));self.assertEqual(z,m.proposals(Context.freeze(ds,15,'long'),[0,14],15))

    def test_clock_scope_does_not_modify_PT_rating_proposals(self):
        old=clock_reaction_price_tie.proposals;pt=pt_reaction_numeric.proposals
        with self.assertRaises(RuntimeError):
            with m.candidate_scope():
                self.assertIs(pt_reaction_numeric.proposals,pt);raise RuntimeError('sentinel')
        self.assertIs(clock_reaction_price_tie.proposals,old)
