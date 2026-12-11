import unittest
import numpy as np
from .contracts import Context
from .pt_time_persistence import measure,state
from .pt_persistent_quality import features


class SpacingPersistenceTest(unittest.TestCase):
    def rows(self):
        rows=[dict(time=str(i),Open=8.1,High=8.4,Low=8.,Close=8.2) for i in range(45)]
        for i in (3,5,8,20,24,38):rows[i].update(Open=9.5,High=10.2,Low=9.,Close=9.8)
        return rows
    def test_critical_gap_search_matches_exhaustive_integer_search(self):
        rows=self.rows();result=measure(rows,[9.5,10.5]);unit=result['unit']
        feasible=[g for g in range(1,len(rows)+1) if sum(e['strong_geometric_retreat'] for e in state(rows,[9.5,10.5],unit,g))>=3]
        self.assertEqual(result['maximum_supported_index_gap'],max(feasible,default=0))
        self.assertGreater(result['value'],0.)
        rng=np.random.default_rng(317)
        for _ in range(8):
            rows=[dict(Open=8.1,High=8.4,Low=8.,Close=8.2) for _ in range(32)]
            for i in rng.choice(np.arange(1,30),size=8,replace=False):rows[i].update(Open=9.5,High=10.2,Low=9.,Close=9.8)
            r=measure(rows,[9.5,10.5]);full=[g for g in range(1,len(rows)+1) if sum(e['strong_geometric_retreat'] for e in state(rows,[9.5,10.5],r['unit'],g))>=3]
            self.assertEqual(r['maximum_supported_index_gap'],max(full,default=0))
    def test_two_reactions_do_not_invent_a_third(self):
        rows=self.rows()
        for i in (5,8,20,24):rows[i].update(Open=8.,High=8.8,Low=7.,Close=8.)
        self.assertEqual(measure(rows,[9.5,10.5])['value'],0.)
    def test_feature_is_direction_and_scale_equivariant(self):
        rows=self.rows();ds=dict(bars=rows);a=features(Context.freeze(ds,44,'long',[0,43],44),[9.5,10.5])
        mirror={**ds,'bars':[{**r,'Open':100-3*r['Open'],'Close':100-3*r['Close'],
            'High':100-3*r['Low'],'Low':100-3*r['High']} for r in rows]}
        b=features(Context.freeze(mirror,44,'short',[0,43],44),[68.5,71.5])
        np.testing.assert_allclose(a.facts['vector'],b.facts['vector'],atol=1e-10)
    def test_no_bar_after_quality_window_enters_spacing_or_old_features(self):
        ds=dict(bars=self.rows());a=features(Context.freeze(ds,44,'long',[0,40],41),[9.5,10.5])
        for r in ds['bars'][41:]:r.update(Open=1e4,High=1e4,Low=1e4,Close=1e4)
        b=features(Context.freeze(ds,44,'long',[0,40],41),[9.5,10.5])
        self.assertEqual(a.facts,b.facts)
    def test_adapter_restores_the_old_quality_module_on_failure(self):
        from . import bound_quality_runtime
        from .persistent_quality_runtime import feature_scope
        from .pt_persistent_quality import assess
        old=bound_quality_runtime.assess
        with self.assertRaises(RuntimeError):
            with feature_scope():
                self.assertIs(bound_quality_runtime.assess,assess);raise RuntimeError('fixture')
        self.assertIs(bound_quality_runtime.assess,old)
