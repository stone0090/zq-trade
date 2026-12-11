import unittest
from unittest.mock import Mock,patch
from dataclasses import replace
from .contracts import Context,ModuleResult
from .lk_price_window import clip_object,produce,candidate_scope
from . import lk_market_price as bound

class PriceWindowTest(unittest.TestCase):
    def setUp(self):
        bars=[dict(Open=10.+i/100,High=11.+i/100,Low=9.+i/100,Close=10.2+i/100,time=str(i)) for i in range(30)];self.ctx=Context.freeze(dict(bars=bars,cutoff='29'),29,'long');self.obs=dict(span=[5,26]);self.obj=ModuleResult('pt',self.ctx.key,'old','measured',dict(launch_hypothesis=27),dict(parent=[5,29],price_window=[5,28],reaction_window=[5,26]));self.selector=Mock();self.selector.predict.return_value=[2.,1.]
    def test_clips_only_history_bounds_keeps_clock_launch_and_selector(self):
        options=[dict(center=10.,coords=[8,20],x=[1]),dict(center=10.5,coords=[9,21],x=[2])]
        with patch('scripts.v3_benchmark.modular_v5.lk_price_window.expanded_pair',return_value=((options,2.),[])) as pool:
            r=clip_object(self.ctx,self.obs,self.obj,self.selector)
        pool.assert_called_once_with(self.ctx,[5,26],27);self.selector.predict.assert_called_once_with([[1],[2]]);self.assertEqual(r.facts['selected_center'],10.5);self.assertEqual(r.facts['original_market_parent'],[5,29]);self.assertEqual(r.spans['price_window'],[5,26]);self.assertEqual(r.context_key,self.ctx.key)
    def test_unchanged_history_reuses_identical_object(self):
        old=replace(self.obj,spans={**self.obj.spans,'price_window':[5,26]})
        with patch('scripts.v3_benchmark.modular_v5.lk_price_window.expanded_pair') as pool:self.assertIs(clip_object(self.ctx,self.obs,old,self.selector),old)
        pool.assert_not_called()
    def test_empty_pool_is_missing_not_zero_price(self):
        with patch('scripts.v3_benchmark.modular_v5.lk_price_window.expanded_pair',return_value=([],[])):r=clip_object(self.ctx,self.obs,self.obj,self.selector)
        self.assertEqual(r.status,'missing_evidence');self.assertNotIn('selected_band',r.facts)
    def test_expected_bounds_and_different_parent_rejected(self):
        with self.assertRaises(ValueError):clip_object(replace(self.ctx,parent=(5,26)),self.obs,self.obj,self.selector)
        with self.assertRaises(ValueError):clip_object(self.ctx,dict(span=[6,26]),self.obj,self.selector)
    def test_scope_restores_even_on_exception(self):
        original=bound.produce_from_observed
        with self.assertRaises(RuntimeError):
            with candidate_scope():self.assertIs(bound.produce_from_observed,produce);raise RuntimeError('sentinel')
        self.assertIs(bound.produce_from_observed,original)

if __name__=='__main__':unittest.main()
