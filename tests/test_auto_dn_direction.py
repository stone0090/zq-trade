"""DN determines the program side; synthetic fixtures never use teacher labels."""
import copy,unittest
from unittest.mock import patch
from tests.test_momentum_direction import sample
from core.analyzer.scorer import run_full_analysis
from core.analyzer.momentum import _find_best_breakout
from core.analyzer.squeeze import _count_dn_bars_at_tail
from core.types import GradeScore

class AutoDirectionTests(unittest.TestCase):
    def test_actual_dn_selects_platform_and_release_side(self):
        for event,side,platform in [('bullish','long','resistance'),('bearish','short','support')]:
            frame,dl,pt,ty=sample(event)
            pt.support_score=GradeScore.A
            with patch('core.analyzer.scorer.analyze_structure',return_value=dl),patch('core.analyzer.scorer.analyze_platform',side_effect=lambda *a,**kw:copy.deepcopy(pt)),patch('core.analyzer.scorer.analyze_squeeze',side_effect=lambda *a,**kw:copy.deepcopy(ty)):
                card=run_full_analysis(frame,market='us',direction='auto')
            self.assertEqual(card.analysis_direction,side)
            self.assertEqual(card.dn_result.direction,event)
            self.assertEqual(card.sf_result.direction,event)
            self.assertEqual(card.pt_result.platform_type,platform)
            self.assertEqual(card.direction_resolution['status'],'observed')

    def test_absent_dn_does_not_default_to_long(self):
        frame,dl,pt,ty=sample();frame.iloc[-1]=frame.iloc[0]
        with patch('core.analyzer.scorer.analyze_structure',return_value=dl),patch('core.analyzer.scorer.analyze_platform',return_value=pt),patch('core.analyzer.scorer.analyze_squeeze',return_value=ty):
            card=run_full_analysis(frame,market='us',direction='auto')
        self.assertEqual(card.analysis_direction,'unknown')
        self.assertTrue(card.dn_result.pending)
        self.assertNotIn(card.position_size,('1R','0.5R'))

    def test_newer_opposite_dn_is_not_hidden_by_older_stronger_break(self):
        frame,*_=sample();frame.iloc[11]=[10,13,9.9,12,100]
        self.assertEqual(_find_best_breakout(frame,11,13,10.2,9.8,.2,1)[1],'bearish')
        self.assertEqual(_find_best_breakout(frame,11,13,10.2,9.8,.2,1,direction='bullish')[1],'bullish')
        frame.iloc[11]=[10,10.1,7,8,100];frame.iloc[13]=[10,11,9.9,10.9,100]
        self.assertEqual(_find_best_breakout(frame,11,13,10.2,9.8,.2,1)[1],'bullish')

    def test_short_ty_excludes_downward_launch_only(self):
        frame,dl,pt,ty=sample();pt.support_zone_low=9.8;pt.resistance_zone_high=10.2
        self.assertEqual(_count_dn_bars_at_tail(frame,pt,.2,direction='bearish'),1)
        self.assertEqual(_count_dn_bars_at_tail(frame,pt,.2,direction='bullish'),0)

    def test_bearish_chart_draws_support_instead_of_resistance(self):
        from core.report.chart import _draw_pt
        from unittest.mock import Mock
        _,dl,pt,_=sample()
        pt.platform_type='support'
        with patch('core.report.chart._draw_one_platform') as draw:
            _draw_pt(Mock(),pt,dl,market='us')
        draw.assert_called_once()
        self.assertEqual(draw.call_args.args[-1],'支撑')
        self.assertEqual(draw.call_args.args[3],pt.support_price)

    def test_bearish_gap_does_not_manufacture_support_tests(self):
        import pandas as pd
        from core.analyzer.platform import analyze_platform
        from core.types import StructureResult
        history=pd.DataFrame([dict(Open=99.1,High=99.4,Low=98.8,Close=99.2,Volume=100.) for _ in range(101)])
        frame=pd.concat([history,pd.DataFrame([dict(Open=97.,High=97.5,Low=96.,Close=96.5,Volume=500.)])],ignore_index=True)
        def analyze(f):
            dl=StructureResult(passed=True,kline_count=len(f),structure_start_idx=0,structure_end_idx=len(f)-1)
            return analyze_platform(f,dl,market='us',entry_direction='bearish')
        prior,current=analyze(history),analyze(frame)
        self.assertEqual(current.excluded_terminal_gap_idx,len(frame)-1)
        self.assertEqual(current.support_touches,prior.support_touches)
        self.assertEqual(current.support_body_penetrations,prior.support_body_penetrations)

if __name__=='__main__':unittest.main()
