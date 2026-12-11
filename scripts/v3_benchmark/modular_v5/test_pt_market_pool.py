import unittest
from unittest.mock import Mock,patch
from .contracts import Context,ModuleResult
from .pt_market_pool import PTMarketPool


class PTMarketPoolTest(unittest.TestCase):
    def context(self,**kwargs):
        data=dict(bars=[dict(time=str(i),Open=9.,High=10.,Low=8.,Close=9.) for i in range(50)],cutoff='49')
        return Context.freeze(data,49,'long',**kwargs)

    def test_reference_parent_rejected(self):
        with self.assertRaises(ValueError):
            PTMarketPool().produce(self.context(parent=[1,48]),object())

    def fixture(self):
        context=self.context();pool=PTMarketPool();selector=Mock()
        selector.predict.return_value=[.4,.1]
        facts=dict(selected_center=9.5,selected_band=[9.4,9.6],
            selected_coords=[15,35],launch_hypothesis=49)
        observation=ModuleResult('pt',context.key,'mock','measured',facts,
            dict(parent_hypothesis=[10,48]))
        pool.producer.pairs[(context.key,(10,48),'numeric')]=([
            dict(center=9.,coords=[],x=[1.]),
            dict(center=9.5,coords=[15,35],x=[2.])],.2)
        return context,pool,selector,observation

    def test_preserves_candidate_order_scores_and_winner_without_grade(self):
        context,pool,selector,observation=self.fixture()
        with patch.object(pool.producer,'produce',return_value=observation) as produce:
            result=pool.produce(context,selector)
        produce.assert_called_once_with(context,selector)
        self.assertEqual(result.facts['winner_index'],1)
        self.assertEqual([c['center'] for c in result.facts['candidates']],[9.,9.5])
        self.assertIsNone(result.grade)
        self.assertNotIn('vector',result.facts)

    def test_missing_evidence_not_empty_measured_pool(self):
        context=self.context();pool=PTMarketPool()
        missing=ModuleResult('pt',context.key,'mock','missing_evidence',
            dict(reason='missing_market_parent'),{})
        with patch.object(pool.producer,'produce',return_value=missing):
            result=pool.produce(context,object())
        self.assertEqual(result.status,'missing_evidence')
        self.assertNotIn('candidates',result.facts)

    def test_nonfinite_or_inconsistent_winner_rejected(self):
        context,pool,selector,observation=self.fixture()
        with patch.object(pool.producer,'produce',return_value=observation):
            for costs in ([float('nan'),.1],[.1,.4]):
                selector.predict.return_value=costs
                with self.assertRaises(ValueError):pool.produce(context,selector)


if __name__=='__main__':unittest.main()
