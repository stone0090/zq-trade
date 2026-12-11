import unittest
from copy import deepcopy
import numpy as np
from .contracts import Context
from .price_bound_events import ReactionEventLedger


def market():
    ds=dict(bars=[dict(time=str(i),Open=8.,High=9.,Low=6.,Close=8.) for i in range(45)],cutoff='44')
    for i in (5,10,15):ds['bars'][i]['High']=10.
    for i,o,c in [(41,10.6,10.8),(42,10.8,11.4),(43,11.4,11.8),(44,11.8,20.)]:ds['bars'][i].update(Open=o,Close=c,High=c+.2,Low=o-.2)
    return ds


def observation(ds,at=41,side='long',band=(9.5,10.5),center=10.,pivots=(5,10,15)):
    return dict(at=at,side=side,status='measured',context_key=Context.freeze(ds,at,side).key,facts=dict(value=1.,candidate_at=at,measurement_cutoff=39,selected_band=list(band),selected_center=center,selected_pivots=list(pivots)),spans=dict(parent=[0,39]))


class PriceBoundEventTests(unittest.TestCase):
    def result(self,ds,at=44,rows=None,side='long'):
        rows=[observation(ds,side=side)] if rows is None else rows
        return ReactionEventLedger(ds,rows).assess(Context.freeze(ds,at,side))

    def test_gap_is_not_body_passage_and_fourth_body_cannot_restart_window(self):
        r=self.result(market());obj=r.facts['hypotheses'][0];upper=obj['landmarks']['upper']
        self.assertEqual(upper['first_gap_open_beyond'],41);self.assertIsNone(upper['first_body_passage']);self.assertEqual(upper['first_touch'],41)
        self.assertEqual(upper['body_span'],[41,43]);self.assertTrue(upper['expired_first3']);self.assertFalse(upper['within_first3']);self.assertAlmostEqual(sum(upper['bodies']),1.2)
        self.assertEqual(obj['pivots'],[5,10,15]);self.assertIsNone(r.grade);self.assertIsNone(r.facts['selection']);self.assertFalse(r.facts['eligibility_certified'])

    def test_return_is_explicit_and_does_not_restart_at_later_strong_body(self):
        ds=market();ds['bars'][42].update(Open=10.8,Close=9.,Low=8.8,High=11.);ds['bars'][43].update(Open=9.2,Low=9.,Close=11.8,High=12.);r=self.result(ds);center=r.facts['hypotheses'][0]['landmarks']['center']
        self.assertEqual(center['close_returns'],[42]);self.assertEqual(center['first_body_passage'],43);self.assertEqual(center['first_touch'],41);self.assertEqual(center['body_span'],[41,43])

    def test_distinct_price_objects_do_not_borrow_reactions_or_events(self):
        ds=market()
        for i in (6,11,16):ds['bars'][i]['High']=12.5
        rows=[observation(ds),observation(ds,at=44,band=(12.,13.),center=12.5,pivots=(6,11,16))];r=self.result(ds,rows=rows)
        self.assertEqual(len(r.facts['hypotheses']),2);self.assertEqual(len({v['object_id'] for v in r.facts['hypotheses']}),2)
        by={v['center']:v for v in r.facts['hypotheses']};self.assertEqual(by[12.5]['pivots'],[6,11,16]);self.assertEqual(by[12.5]['landmarks']['center']['first_body_passage'],44);self.assertNotEqual(by[10.]['landmarks']['center']['first_touch'],44)

    def test_closed_context_and_future_invariance(self):
        ds=market();a=self.result(ds,at=42);future=deepcopy(ds);future['bars'][44].update(Open=100.,Close=200.,Low=90.,High=210.)
        self.assertEqual(self.result(future,at=42),a)
        ledger=ReactionEventLedger(ds,[observation(ds)])
        with self.assertRaises(ValueError):ledger.assess(Context(ds,42,'long'))
        with self.assertRaises(ValueError):ledger.assess(Context.freeze(ds,42,'long',parent=[0,39]))

    def test_affine_and_mirror_event_and_body_invariance(self):
        ds=market();a=self.result(ds).facts['hypotheses'][0]['landmarks'];scaled=deepcopy(ds)
        for b in scaled['bars']:
            for k in ('Open','High','Low','Close'):b[k]=b[k]*3+20
        b=self.result(scaled,rows=[observation(scaled,band=(48.5,51.5),center=50.)]).facts['hypotheses'][0]['landmarks']
        mirror=deepcopy(ds)
        for v in mirror['bars']:
            o,h,l,c=[v[k] for k in ('Open','High','Low','Close')];v.update(Open=40-o,High=40-l,Low=40-h,Close=40-c)
        c=self.result(mirror,side='short',rows=[observation(mirror,side='short',band=(29.5,30.5),center=30.)]).facts['hypotheses'][0]['landmarks']
        for k in a:
            for field in ('first_touch','first_body_passage','first_gap_open_beyond','age_from_first_touch','body_span'):self.assertEqual(a[k][field],b[k][field]);self.assertEqual(a[k][field],c[k][field])
            self.assertAlmostEqual(a[k]['body_sum_in_object_units'],b[k]['body_sum_in_object_units']);self.assertAlmostEqual(a[k]['body_sum_in_object_units'],c[k]['body_sum_in_object_units'])

    def test_wrong_cache_label_injection_and_pivot_object_rejected(self):
        ds=market();bad=observation(ds);bad['facts']['grade']='A'
        with self.assertRaises(ValueError):ReactionEventLedger(ds,[bad])
        bad=observation(ds);bad['context_key']='wrong'
        with self.assertRaises(ValueError):self.result(ds,rows=[bad])
        bad=observation(ds);bad['facts']['selected_band']=[11.,12.];bad['facts']['selected_center']=11.5
        with self.assertRaises(ValueError):self.result(ds,rows=[bad])
        missing=dict(at=41,side='long',status='missing_evidence',context_key=Context.freeze(ds,41,'long').key,facts=dict(value=None),spans={})
        r=self.result(ds,rows=[missing]);self.assertEqual(r.status,'missing_evidence');self.assertEqual(r.facts['hypotheses'],[])


if __name__=='__main__':unittest.main()
