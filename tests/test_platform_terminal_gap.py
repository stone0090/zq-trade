"""The current full gap cannot invalidate or manufacture historical PT tests."""
import copy
import unittest

import pandas as pd

from core.analyzer.platform import analyze_platform
from core.types import AnalyzerConfig, GradeScore, StructureResult


class TerminalGapPlatformTests(unittest.TestCase):
    def history(self,n=101):
        frame=pd.DataFrame([dict(Open=99.1,High=99.4,Low=98.8,Close=99.2,Volume=100) for _ in range(n)])
        frame.index=pd.date_range('2026-01-05 10:30',periods=n,freq='h')
        return frame

    def append(self,history,row):
        return pd.concat([history,pd.DataFrame([dict(zip(['Open','High','Low','Close','Volume'],row))],index=[history.index[-1]+pd.Timedelta(hours=1)])])

    def analyze(self,frame,direction='bullish'):
        structure=StructureResult(passed=True,kline_count=len(frame),structure_start_idx=0,structure_end_idx=len(frame)-1)
        before=copy.deepcopy(structure)
        result=analyze_platform(frame,structure,AnalyzerConfig(),market='cn',entry_direction=direction)
        self.assertEqual(structure,before)
        return result

    def test_fresh_full_gap_is_neither_old_penetration_nor_new_historical_test(self):
        history=self.history();frame=self.append(history,[101,102,100.5,101.8,500])
        original=frame.copy(deep=True)
        legacy=self.analyze(frame,None);prior=self.analyze(history,None);fixed=self.analyze(frame)
        self.assertEqual(legacy.resistance_body_penetrations,1)
        self.assertEqual(fixed.resistance_body_penetrations,prior.resistance_body_penetrations)
        self.assertEqual(fixed.resistance_touch_count,prior.resistance_touch_count)
        self.assertEqual(fixed.resistance_touches,prior.resistance_touches)
        self.assertEqual(fixed.resistance_zone_high,prior.resistance_zone_high)
        self.assertEqual(fixed.resistance_score,prior.resistance_score)
        self.assertEqual(fixed.historical_evaluation_end_idx,len(history)-1)
        self.assertEqual(fixed.excluded_terminal_gap_idx,len(frame)-1)
        pd.testing.assert_frame_equal(frame,original)

    def test_gap_cannot_supply_a_missing_third_historical_test(self):
        history=self.history(35);frame=self.append(history,[101,102,100.5,101.8,500])
        prior=self.analyze(history,None);fixed=self.analyze(frame)
        self.assertLess(prior.resistance_touch_count,3)
        self.assertEqual(fixed.resistance_touch_count,prior.resistance_touch_count)
        self.assertEqual(fixed.resistance_score,GradeScore.C)

    def test_older_penetration_and_insufficient_recovery_are_preserved(self):
        history=self.history();history.iloc[50]=[101,102,100.5,101.5,100]
        frame=self.append(history,[103,104,102.5,103.5,500])
        prior=self.analyze(history,None);fixed=self.analyze(frame)
        self.assertGreater(prior.resistance_body_penetrations,0)
        self.assertEqual(fixed.resistance_body_penetrations,prior.resistance_body_penetrations)
        self.assertEqual(fixed.resistance_post_pen_tests,prior.resistance_post_pen_tests)
        self.assertEqual(fixed.resistance_score,prior.resistance_score)

    def test_existing_outside_run_cannot_be_erased_as_a_new_gap(self):
        history=self.history();history.iloc[-1]=[101,102,100.5,101.5,100]
        frame=self.append(history,[103,104,102.5,103.5,500])
        fixed=self.analyze(frame)
        self.assertEqual(fixed.excluded_terminal_gap_idx,-1)
        self.assertGreater(fixed.resistance_body_penetrations,0)
        self.assertEqual(fixed.resistance_score,GradeScore.C)

    def test_overlapping_bar_or_wrong_direction_does_not_get_gap_exception(self):
        history=self.history()
        for row in ([101,102,99.3,101.8,500],[100,102,99.4,101.8,500]):
            fixed=self.analyze(self.append(history,row))
            self.assertEqual(fixed.excluded_terminal_gap_idx,-1)
        self.assertEqual(self.analyze(self.append(history,[101,102,100.5,101.8,500]),'bearish').excluded_terminal_gap_idx,-1)

    def test_no_gap_and_preexisting_structure_end_keep_original_evaluation(self):
        history=self.history();same=self.analyze(history)
        self.assertEqual(same.excluded_terminal_gap_idx,-1)
        frame=self.append(history,[101,102,100.5,101.8,500])
        structure=StructureResult(passed=True,kline_count=len(history),structure_start_idx=0,structure_end_idx=len(history)-1)
        pt=analyze_platform(frame,structure,market='cn',entry_direction='bullish')
        self.assertEqual(pt.excluded_terminal_gap_idx,-1)
        self.assertEqual(pt.resistance_body_penetrations,0)


if __name__=='__main__':unittest.main()
