import unittest
from copy import deepcopy
from .contracts import Context,digest
from .reaction_history_source import measure_from_parent_cache
from .clock_reaction_price_tie import measure as old_measure
from . import test_clock_reaction_price as fixtures


def cache(ds,at,parent):
    return dict(at=at,side='long',status='measured',facts=dict(measurement_cutoff=at-1,input_sha=digest(Context.freeze(ds,at-1,'long').dataset)),spans=dict(parent=parent))


def interaction_market():
    ds=dict(bars=[dict(time=str(i),Open=9.5,High=10.,Low=9.,Close=9.5) for i in range(57)],cutoff='56')
    for i in (5,15,25):ds['bars'][i].update(Open=11.5,High=12.,Low=11.,Close=11.5)
    ds['bars'][30].update(Open=12.9,High=13.6,Low=12.6,Close=13.2);ds['bars'][31].update(Open=13.3,High=13.4,Low=9.,Close=9.2)
    for i in (34,36,41,43):ds['bars'][i].update(Open=10.,High=11.8,Low=8.6,Close=10.)
    for i in (35,42):ds['bars'][i].update(Open=11.,High=12.,Low=10.5,Close=11.5)
    ds['bars'][56].update(Open=12.9,High=14.,Low=12.5,Close=13.6)
    return ds


class ReactionHistoryTests(unittest.TestCase):
    def test_original_observation_exact_and_original_prefix_retained(self):
        ds=fixtures.dataset();ctx=Context.freeze(ds,56,'long');r=measure_from_parent_cache(ctx,cache(ds,56,[0,55]));old=old_measure(ctx,[0,55]);base=r['arms']['original']
        self.assertEqual((base['observation']['status'],base['observation']['facts'],base['observation']['spans']),(old.status,old.facts,old.spans))
        for arm in r['arms'].values():self.assertEqual(arm['candidates'][:len(base['candidates'])],base['candidates'])
        self.assertIsNone(r['grade']);self.assertFalse(r['eligibility_certified'])

    def test_interacting_factors_keep_price_seeds_and_minimum3(self):
        ds=interaction_market();r=measure_from_parent_cache(Context.freeze(ds,56,'long'),cache(ds,56,[0,55]));by={name:[v for v in a['candidates'] if v['center']==12.] for name,a in r['arms'].items()}
        self.assertFalse(by['original']);self.assertFalse(by['small_test_peaks']);self.assertTrue(by['recovered_history']);self.assertTrue(any(35 in v['pivots'] and 42 in v['pivots'] for v in by['recovered_and_small_tests']))
        seeds={v['center'] for v in r['seed_pool']}
        for a in r['arms'].values():
            for v in a['candidates']:self.assertIn(v['center'],seeds);self.assertGreaterEqual(len(v['pivots']),3);self.assertFalse(v['history']['standard_PT_certified']);self.assertFalse(v['history']['experience_rule_certified'])

    def test_mirror_affine_and_future_invariance(self):
        ds=interaction_market();a=measure_from_parent_cache(Context.freeze(ds,56,'long'),cache(ds,56,[0,55]));future=deepcopy(ds);future['bars'].append(dict(time='57',Open=100.,High=200.,Low=0.,Close=150.));self.assertEqual(a,measure_from_parent_cache(Context.freeze(future,56,'long'),cache(future,56,[0,55])))
        mirrored=deepcopy(ds)
        for b in mirrored['bars']:
            o,h,l,c=[b[k] for k in ('Open','High','Low','Close')];b.update(Open=40-o,High=40-l,Low=40-h,Close=40-c)
        rc=cache(mirrored,56,[0,55]);rc['side']='short';rc['facts']['input_sha']=digest(Context.freeze(mirrored,55,'short').dataset);b=measure_from_parent_cache(Context.freeze(mirrored,56,'short'),rc)
        for name in a['arms']:
            self.assertAlmostEqual(a['arms'][name]['observation']['facts']['value'],b['arms'][name]['observation']['facts']['value']);self.assertEqual([v['pivots'] for v in a['arms'][name]['candidates']],[v['pivots'] for v in b['arms'][name]['candidates']])
        scaled=deepcopy(ds)
        for b in scaled['bars']:
            for k in ('Open','High','Low','Close'):b[k]=b[k]*3+20
        c=measure_from_parent_cache(Context.freeze(scaled,56,'long'),cache(scaled,56,[0,55]))
        for name in a['arms']:self.assertAlmostEqual(a['arms'][name]['observation']['facts']['value'],c['arms'][name]['observation']['facts']['value'])

    def test_arrival_only_depth_witness_is_explicit(self):
        ds=dict(bars=[dict(time=str(i),Open=10.,High=10.6,Low=9.6,Close=10.1) for i in range(57)],cutoff='56')
        for i in (5,15,25):ds['bars'][i].update(Open=11.,High=12.,Low=11. if i==5 else 8.,Close=11.)
        ds['bars'][56].update(Open=12.,High=13.,Low=11.,Close=12.8);r=measure_from_parent_cache(Context.freeze(ds,56,'long'),cache(ds,56,[0,55]));candidates=r['arms']['original']['candidates'];self.assertTrue(candidates)
        w=candidates[0]['pair_witnesses'][0];self.assertTrue(w['depth_only_met_in_arrival_bar']);self.assertFalse(w['intrabar_High_Low_order_known'])

    def test_missing_and_cache_scope_are_not_negative_or_expected_bounds(self):
        ds=fixtures.dataset();r=measure_from_parent_cache(Context.freeze(ds,56,'long'),cache(ds,56,None));self.assertTrue(all(a['observation']['facts']['value'] is None for a in r['arms'].values()))
        with self.assertRaises(ValueError):measure_from_parent_cache(Context.freeze(ds,56,'long',parent=[0,55]),cache(ds,56,[0,55]))
        bad=cache(ds,56,[0,55]);bad['facts']['input_sha']='wrong'
        with self.assertRaises(ValueError):measure_from_parent_cache(Context.freeze(ds,56,'long'),bad)


if __name__=='__main__':unittest.main()
