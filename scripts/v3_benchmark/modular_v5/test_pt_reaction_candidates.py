import unittest
from unittest.mock import patch
import numpy as np
from .contracts import Context
from . import pt_reaction_candidates as m,pt_retained_witness
from .pt_reaction_candidates_runtime import candidate_scope


def market():
    highs=[8,9,12,9,8,9,12,9,8,9,12,9,8,9,13]
    bars=[dict(time=str(i),Open=h-1.5,High=h,Low=h-2,Close=h-1.5,Volume=1) for i,h in enumerate(highs)]
    return dict(symbol='synthetic',period='1h',timezone='UTC',bars=bars,cutoff=bars[-1]['time'])


class TestReactionCandidates(unittest.TestCase):
    def test_frozen_reaction_geometry(self):
        c=Context.freeze(market(),14,'long');r=m.proposals(c,[0,14],14)
        self.assertTrue(r);self.assertEqual(r[0]['pivots'],[2,6,10]);self.assertLess(r[0]['parent'][1],14)

    def test_unfinished_last_retreat_not_a_proposal(self):
        ds=market();ds['bars'][11]['High']=12;ds['bars'][12]['High']=12;ds['bars'][13]['High']=12
        self.assertEqual(m.proposals(Context.freeze(ds,14,'long'),[0,14],14),[])

    def test_closed_prefix_and_affine_geometry(self):
        ds=market();c=Context.freeze(ds,14,'long');old=m.proposals(c,[0,14],14)
        for b in ds['bars']:
            for k in ('Open','High','Low','Close'):b[k]=3*b[k]+7
        new=m.proposals(Context.freeze(ds,14,'long'),[0,14],14)
        self.assertEqual([r['pivots'] for r in old],[r['pivots'] for r in new]);np.testing.assert_allclose([r['center']*3+7 for r in old],[r['center'] for r in new])
        ds['bars'].append(dict(time='future',Open=0,High=10000,Low=-10000,Close=0,Volume=1))
        self.assertEqual(new,m.proposals(Context.freeze(ds,14,'long'),[0,14],14))

    def test_preserves_old_options_and_no_grade(self):
        c=Context.freeze(market(),14,'long');old=dict(center=7.,coords=[],x=[0]*22,grade_features=[0]*35)
        with patch.object(m,'original_prepare',return_value=([old],2.)):
            pair,added=m.expanded_pair(c,[0,14],14)
        self.assertIs(pair[0][0],old);self.assertEqual(pair[1],2.);self.assertTrue(added)
        self.assertNotIn('grade',added[0]);self.assertEqual(len(pair[0][1]['x']),22);self.assertEqual(len(pair[0][1]['grade_features']),35)

    def test_expected_bounds_rejected(self):
        with self.assertRaises(ValueError):m.produce(Context.freeze(market(),14,'long',[0,12],14),None)

    def test_scope_restores_after_error(self):
        old=pt_retained_witness.prepare_expanded
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with candidate_scope():
                self.assertIs(pt_retained_witness.prepare_expanded,m.prepare);raise RuntimeError('sentinel')
        self.assertIs(pt_retained_witness.prepare_expanded,old)
