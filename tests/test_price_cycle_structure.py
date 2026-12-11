"""Price-cycle recovery must not select a date, grade, fixed % or future bar."""
import copy,unittest
import numpy as np
import pandas as pd
from core.analyzer.structure import measure_explicit_structure
from core.analyzer.structure_cycles import recover_price_cycles,confirmed_swings,POLICY
from core.analyzer.scorer import _refine_dl_from_pt
from core.analyzer.platform import analyze_platform
from core.types import AnalyzerConfig

def fixture():
    cycle=np.r_[np.linspace(100,110,15,endpoint=False),np.repeat(110.,5),np.linspace(110,100,15,endpoint=False),np.repeat(100.,5)]
    x=np.r_[np.linspace(140,100,60,endpoint=False),np.tile(cycle,4),np.repeat(100.,15)]
    f=pd.DataFrame(dict(Open=x-.05,High=x+.2,Low=x-.2,Close=x,Volume=100.),index=pd.date_range('2020-01-01',periods=len(x),freq='h'))
    return f,measure_explicit_structure(f,len(f)-85,len(f)-1)

class PriceCycleTests(unittest.TestCase):
    def recover(self,f,seed,**kw):return recover_price_cycles(f,seed,market='us',direction=kw.pop('direction','long'),config=AnalyzerConfig(**kw))
    def test_full_cycles_survive_wide_price_range(self):
        f,seed=fixture();before=copy.deepcopy(seed);n=self.recover(f,seed)
        self.assertEqual(n.boundary_selection_policy,POLICY)
        self.assertLess(n.structure_start_idx,seed.structure_start_idx)
        self.assertGreater(n.range_pct,5.)
        self.assertEqual(seed,before)
        self.assertFalse(n.boundary_evidence['minimum_bars_used_to_select'])
    def test_required_count_and_percent_caps_do_not_pick_recovered_scope(self):
        f,seed=fixture();out=[self.recover(f,seed,dl_min_klines=minimum,dl_max_range_pct=cap) for minimum,cap in [(30,3),(90,5),(400,12)]]
        self.assertEqual(len({(n.structure_start_idx,n.structure_end_idx) for n in out}),1)
        self.assertTrue(out[0].passed);self.assertFalse(out[-1].passed)
    def test_dates_and_price_units_do_not_select_the_boundary(self):
        f,seed=fixture();original=self.recover(f,seed)
        for unit in [.5,100.]:
            changed=f.copy();changed.loc[:,['Open','High','Low','Close']]*=unit
            changed.index=changed.index+pd.Timedelta(days=1000)
            n=self.recover(changed,measure_explicit_structure(changed,seed.structure_start_idx,seed.structure_end_idx))
            self.assertEqual(n.structure_start_idx,original.structure_start_idx)
    def test_short_is_mirrored_and_not_forced_long(self):
        f,seed=fixture();n=self.recover(f,seed)
        reflected=f.copy();reflected.Open=250-f.Open;reflected.Close=250-f.Close
        reflected.High=250-f.Low;reflected.Low=250-f.High
        m=self.recover(reflected,measure_explicit_structure(reflected,seed.structure_start_idx,seed.structure_end_idx),direction='short')
        self.assertEqual(m.structure_start_idx,n.structure_start_idx)
        self.assertEqual(m.boundary_evidence['side'],'support')
    def test_confirmation_never_uses_rows_beyond_right_boundary(self):
        f,seed=fixture();original=self.recover(f,seed)
        future=f.iloc[-20:].copy();future.index=pd.date_range(f.index[-1]+pd.Timedelta(hours=1),periods=len(future),freq='h');future.loc[:,['Open','High','Low','Close']]+=1000
        extended=pd.concat([f,future]);n=self.recover(extended,seed)
        self.assertEqual(n.structure_start_idx,original.structure_start_idx)
        for proposal in n.boundary_evidence['proposals']:
            self.assertTrue(all(e['confirmation_idx']<=seed.structure_end_idx for e in proposal['events']))
    def test_legacy_touch_buffer_cannot_shorten_recovered_unit(self):
        f,seed=fixture();n=self.recover(f,seed);pt=analyze_platform(f,n,market='us');before=copy.deepcopy((n,pt))
        _refine_dl_from_pt(n,pt,df=f);self.assertEqual((n,pt),before)
    def test_same_price_after_a_large_intervening_trend_is_a_new_unit(self):
        f,seed=fixture()
        f.iloc[100:140,f.columns.get_indexer(['Open','High','Low','Close'])]-=25.
        n=self.recover(f,seed)
        self.assertGreaterEqual(n.structure_start_idx,139)
        # Conservatively retaining the original seed is also valid when the
        # remaining episode lacks two confirmed returns at multiple scales.
        if n is not seed:
            self.assertTrue(all(e['touch_idx']>140 for p in n.boundary_evidence['proposals'] for e in p['events']))
        self.assertLessEqual(n.structure_start_idx,seed.structure_start_idx)

    def test_other_seed_levels_are_tried_without_switching_the_recovered_level(self):
        from unittest.mock import patch
        from core.types import PlatformResult
        f,seed=fixture()
        platform=PlatformResult(platform_type='resistance',resistance_price=111.,
            resistance_zone_low=110.9,resistance_zone_high=111.1,
            all_candidates=[(110.2,3)])
        with patch('core.analyzer.structure_cycles.analyze_platform',return_value=platform):
            n=self.recover(f,seed)
        self.assertLess(n.structure_start_idx,seed.structure_start_idx)
        levels=n.boundary_evidence['candidate_levels']
        self.assertAlmostEqual(levels['resistance'][0],110.2)
        pt=analyze_platform(f,n,market='us',candidate_levels=levels)
        self.assertAlmostEqual(pt.resistance_price,110.2)
        self.assertGreaterEqual(pt.resistance_touch_count,2)

    def test_initial_one_way_approach_is_not_counted_as_the_repeated_range(self):
        f,seed=fixture()
        x=np.r_[np.linspace(50,110,80,endpoint=False),f.Close.iloc[60:].to_numpy()]
        f=pd.DataFrame(dict(Open=x-.05,High=x+.2,Low=x-.2,Close=x,Volume=100.),index=pd.date_range('2020-01-01',periods=len(x),freq='h'))
        seed=measure_explicit_structure(f,len(f)-85,len(f)-1)
        n=self.recover(f,seed)
        self.assertLess(n.structure_start_idx,seed.structure_start_idx)
        self.assertGreater(float(f.Close.iloc[n.structure_start_idx]),95.)

    def test_flat_and_one_way_prices_do_not_manufacture_cycles(self):
        for x in [np.ones(200)*100,np.linspace(100,150,200)]:
            f=pd.DataFrame(dict(Open=x,High=x+.1,Low=x-.1,Close=x,Volume=100.),index=pd.date_range('2020-01-01',periods=len(x),freq='h'))
            seed=measure_explicit_structure(f,150,199)
            self.assertIs(self.recover(f,seed),seed)

if __name__=='__main__':unittest.main()
