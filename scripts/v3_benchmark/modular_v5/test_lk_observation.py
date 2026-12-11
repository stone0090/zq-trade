import unittest
import numpy as np
from .contracts import Context
from .lk_observation import measure


def dataset(prices):
    return dict(symbol='fixture',bars=[dict(time=str(i).zfill(5),Open=float(c)-.1,
        High=float(c)+.5,Low=float(c)-.5,Close=float(c)) for i,c in enumerate(prices)])


class SeparateContourTest(unittest.TestCase):
    def test_no_posthead_pullback_does_not_hide_distribution(self):
        ds=dataset([10-i*.1 for i in range(20)]+[8+i*.2 for i in range(12)])
        r=measure(Context.freeze(ds,31,'long',[0,31]))
        self.assertEqual(r.status,'measured')
        self.assertEqual(r.facts['legacy_local_pullback']['status'],'missing_evidence')
        self.assertEqual(r.facts['tail_distribution']['last8']['bars'],8)
        self.assertEqual(r.facts['shoulder_coordinates']['status'],'not_inferred')
        self.assertEqual(r.facts['cutoff_role'],'closed_observation_parent')
    def test_mirror_scale_preserves_dimensionless_facts_and_turns(self):
        ds=dataset([10,9,8,7,6,5,6,7,8,9,8,7,6.5,7,8,8.3,8.2,8.4,8.3,8.5])
        a=measure(Context.freeze(ds,19,'long',[0,19]))
        mirror={**ds,'bars':[{**r,'Open':100-3*r['Open'],'Close':100-3*r['Close'],
            'High':100-3*r['Low'],'Low':100-3*r['High']} for r in ds['bars']]}
        b=measure(Context.freeze(mirror,19,'short',[0,19]))
        np.testing.assert_allclose(a.facts['parent_distribution']['vector'],b.facts['parent_distribution']['vector'],atol=1e-10)
        self.assertEqual(a.facts['turns']['peaks'],b.facts['turns']['peaks'])
        self.assertEqual(a.facts['turns']['lows'],b.facts['turns']['lows'])
        for key in a.facts['tail_distribution']:
            np.testing.assert_allclose(list(a.facts['tail_distribution'][key].values()),list(b.facts['tail_distribution'][key].values()),atol=1e-10)
    def test_launch_and_later_prices_cannot_change_prelaunch_facts(self):
        ds=dataset(10+np.sin(np.arange(45)))
        a=measure(Context.freeze(ds,39,'long',[0,34],35))
        for r in ds['bars'][35:]:r.update(Open=1e5,Close=1e5,High=1e5+1,Low=1e5-1)
        b=measure(Context.freeze(ds,39,'long',[0,34],35))
        self.assertEqual(a.facts,b.facts);self.assertEqual(a.spans,b.spans)
        self.assertNotEqual(a.context_key,b.context_key)
        self.assertTrue(all(span[1]<35 for span in a.spans.values() if span))
        self.assertEqual(a.facts['cutoff_role'],'before_supplied_launch')
    def test_missing_or_short_parent_has_explicit_reason(self):
        ds=dataset(range(12))
        for parent,reason in [(None,'missing_parent'),([5,11],'parent_shorter_than9_closed_bars')]:
            r=measure(Context.freeze(ds,11,'long',parent));self.assertEqual(r.status,'missing_evidence');self.assertEqual(r.facts['reason'],reason)
