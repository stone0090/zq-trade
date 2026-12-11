import unittest
import numpy as np
from .contracts import Context
from .pt import measure,measure_target_event


def dataset(rows):
    return dict(symbol='TEST',bars=[dict(time=str(i),Open=o,High=h,Low=l,Close=c) for i,(o,h,l,c) in enumerate(rows)])


class PTTest(unittest.TestCase):
    def test_adjacent_touches_are_one_test_and_pending_is_not_completed(self):
        ds=dataset([(9.4,9.6,9.3,9.4),(9.7,10.02,9.6,9.9),(9.9,10.04,9.8,9.95),
            (9.7,9.8,9.5,9.6),(9.8,10.05,9.7,9.9),(9.6,9.7,9.4,9.6),
            (9.8,10.,9.7,9.9),(9.6,9.7,9.4,9.6),(9.8,10.03,9.7,9.9),(10.,10.3,9.9,10.2)])
        r=measure(Context.freeze(ds,9,'long',(0,8)),[10.,10.1]).facts
        self.assertEqual(r['completed_post_recovery_count'],3)
        self.assertEqual(r['events']['pending_return'],8)
        self.assertEqual(r['events']['completed_returns'][0],[1,2,3])

    def test_body_cross_and_gap_cross_are_distinct(self):
        ds=dataset([(9.4,9.6,9.3,9.5),(9.7,10.4,9.6,10.3),(10.3,10.5,10.2,10.4),
            (9.5,9.7,9.3,9.4),(10.4,10.6,10.3,10.5),(10.5,10.6,10.4,10.5)])
        e=measure(Context.freeze(ds,5,'long',(0,4)),[10.,10.1]).facts['events']
        self.assertEqual(e['body_cross_direction'],[1]);self.assertEqual(e['gap_cross_direction'],[4])
        self.assertEqual(e['gap_cross_opposite'],[3])

    def test_overshooting_outer_wick_is_separate_from_inner_band_count(self):
        ds=dataset([(9.4,9.6,9.3,9.5),(9.7,10.8,9.6,9.9),(9.6,9.7,9.4,9.6),
            (9.5,9.6,9.4,9.5),(9.5,9.6,9.4,9.5),(9.5,9.6,9.4,9.5)])
        r=measure(Context.freeze(ds,5,'long',(0,4)),[10.,10.1]).facts
        self.assertEqual(r['completed_post_recovery_count'],1)
        self.assertEqual(r['inner_only_post_recovery_count'],0)

    def test_mirror_and_parent_bounds(self):
        ds=dataset([(9.4,9.6,9.3,9.5),(9.7,10.1,9.6,9.9),(9.6,9.7,9.4,9.6),
            (9.8,10.05,9.7,9.9),(9.6,9.7,9.4,9.6),(9.5,9.6,9.4,9.5)])
        short={**ds,'bars':[{**b,'Open':30-b['Open'],'High':30-b['Low'],'Low':30-b['High'],'Close':30-b['Close']} for b in ds['bars']]}
        a=measure(Context.freeze(ds,5,'long',(0,4)),[10.,10.1]).facts
        b=measure(Context.freeze(short,5,'short',(0,4)),[19.9,20.]).facts
        self.assertEqual(a['events'],b['events'])
        np.testing.assert_allclose(a['legacy_layer_vector'],b['legacy_layer_vector'],atol=1e-10)

    def test_future_cannot_complete_pending_test(self):
        ds=dataset([(9.4,9.6,9.3,9.5),(9.7,10.1,9.6,9.9),(9.6,9.7,9.4,9.6),
            (9.8,10.05,9.7,9.9),(9.6,9.7,9.4,9.6),(9.5,9.6,9.4,9.5)])
        a=Context.freeze(ds,3,'long',(0,3));r=measure(a,[10.,10.1]).facts
        self.assertEqual(r['completed_post_recovery_count'],1)
        ds['bars'][4].update(High=99,Close=99)
        self.assertEqual(r,measure(Context.freeze(ds,3,'long',(0,3)),[10.,10.1]).facts)


if __name__=='__main__':unittest.main()
