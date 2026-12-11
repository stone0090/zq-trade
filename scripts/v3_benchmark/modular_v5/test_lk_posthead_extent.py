import unittest
from copy import deepcopy
from .lk_posthead_extent import geometry,alter,candidate_scope,produce
from .contracts import Context
from . import lk_partial


class ExtentTest(unittest.TestCase):
    def setUp(self):
        self.bars=[dict(Open=50+i/10,High=51+i/10,Low=49+i/10,Close=50+i/10,time=str(i)) for i in range(90)]

    def test_long_range_and_short_range_have_explicit_roles(self):
        r=geometry([5,79],20,self.bars,'long');self.assertEqual(r['ranges']['legacy32']['span'],[48,79]);self.assertEqual(r['ranges']['posthead']['span'],[21,79]);self.assertEqual(r['whole_shoulder'],'not_inferred')
        s=geometry([5,40],20,self.bars,'long');self.assertEqual(s['ranges']['legacy32'],s['ranges']['posthead'])

    def test_affine_mirror_and_future_independence(self):
        original=geometry([5,79],20,self.bars,'long');affine=deepcopy(self.bars);mirror=deepcopy(self.bars)
        for b in affine:
            for k in ['Open','High','Low','Close']:b[k]=3*b[k]+100
        for b in mirror:
            b.update(Open=200-b['Open'],High=200-b['Low'],Low=200-b['High'],Close=200-b['Close'])
        for r in [geometry([5,79],20,affine,'long'),geometry([5,79],20,mirror,'short')]:
            for mode in ['legacy32','posthead']:
                for k,v in original['ranges'][mode]['late_facts'].items():self.assertAlmostEqual(v,r['ranges'][mode]['late_facts'][k],places=11)
        self.bars[89]['Close']=9999;self.assertEqual(original,geometry([5,79],20,self.bars,'long'))

    def test_only_four_measurements_and_range_metadata_change(self):
        o=dict(span=[5,79],head=20,facts=dict(shoulder_above_head=7,local_pullback_present=0,late_median=0,late_floor=0,late_spread=0,late_directness=0),late_context=[48,79],shoulder_coordinates='not_inferred')
        self.assertIs(alter(o,self.bars,'long','legacy32'),o);new=alter(o,self.bars,'long','posthead');self.assertEqual(new['facts']['shoulder_above_head'],7);self.assertEqual(new['facts']['local_pullback_present'],0);self.assertEqual(new['shoulder_coordinates'],'not_inferred');self.assertEqual(o['late_context'],[48,79]);self.assertIsNone(alter(None,self.bars,'long','posthead'))

    def test_invalid_and_missing_bounds_and_scope_restoration(self):
        with self.assertRaises(ValueError):geometry([5,79],79,self.bars,'long')
        with self.assertRaises(ValueError):geometry([5,99],20,self.bars,'long')
        ds=dict(symbol='SYN',period='1h',cutoff='89',bars=self.bars);r=produce(Context.freeze(ds,79,'long'));self.assertEqual(r.status,'missing_evidence')
        old=lk_partial.enrich
        with self.assertRaises(RuntimeError):
            with candidate_scope('posthead'):
                self.assertIsNot(lk_partial.enrich,old);raise RuntimeError('restore')
        self.assertIs(lk_partial.enrich,old)
