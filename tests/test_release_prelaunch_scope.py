"""The current launch cannot rewrite its preceding release geometry."""
import copy
from dataclasses import asdict, replace
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from core.analyzer.release import analyze_release
from core.analyzer.scorer import run_full_analysis
from core.types import (AnalyzerConfig, StructureResult, MomentumResult,
                        GradeScore, ReleaseLevel, ContourResult, PlatformResult,
                        SqueezeResult)


def frame_and_structure(launch_closes=(11.,), prior=120):
    history = 10 + np.sin(np.arange(prior)) * .005
    close = np.r_[history, launch_closes]
    opens = np.r_[history, np.full(len(launch_closes), 10.)]
    frame = pd.DataFrame(dict(Open=opens, High=np.maximum(opens, close)+.01,
        Low=np.minimum(opens, close)-.01, Close=close, Volume=100.),
        index=pd.date_range('2026-01-01', periods=len(close), freq='h'))
    dl = StructureResult(score=GradeScore.S, passed=True, kline_count=len(close),
        structure_start_idx=0, structure_end_idx=len(close)-1, range_low=9.9, range_high=10.1)
    dn = MomentumResult(pending=False, direction='bullish', broke_platform=True,
        trigger_idx=len(close)-1, merged_count=len(launch_closes), score=GradeScore.S)
    return frame, dl, dn


class ReleasePrelaunchScopeTests(unittest.TestCase):
    def test_launch_strength_cannot_change_identical_prelaunch_geometry(self):
        results=[]
        for close in (11.,20.):
            df,dl,dn=frame_and_structure((close,))
            result=analyze_release(df,dl,direction='bullish',momentum=dn)
            self.assertEqual(result.evaluation_end_idx,119)
            self.assertEqual((result.excluded_launch_start_idx,result.excluded_launch_end_idx),(120,120))
            results.append((result.score,result.tail_drift_pct,result.tail_length))
        self.assertEqual(results[0],results[1])
        self.assertEqual(results[0][0],ReleaseLevel.FIRST)

    def test_all_merged_launch_bars_are_excluded(self):
        results=[]
        for closes in ((10.2,10.5,11.),(11.,17.,25.)):
            df,dl,dn=frame_and_structure(closes)
            result=analyze_release(df,dl,direction='bullish',momentum=dn)
            self.assertEqual(result.evaluation_end_idx,119)
            self.assertEqual((result.excluded_launch_start_idx,result.excluded_launch_end_idx),(120,122))
            results.append((result.score,result.tail_drift_pct))
        self.assertEqual(results[0],results[1])

    def test_does_not_mutate_the_independent_DL_or_input(self):
        df,dl,dn=frame_and_structure();original=df.copy(deep=True);old=asdict(dl)
        analyze_release(df,dl,direction='bullish',momentum=dn)
        self.assertEqual(asdict(dl),old)
        pd.testing.assert_frame_equal(df,original)

    def test_unobserved_or_foreign_or_stale_launch_does_not_invent_boundary(self):
        df,dl,dn=frame_and_structure()
        for change in (dict(pending=True),dict(broke_platform=False),
                       dict(direction='bearish'),dict(trigger_idx=len(df)-2)):
            with self.subTest(change=change):
                result=analyze_release(df,dl,direction='bullish',momentum=replace(dn,**change))
                self.assertEqual(result.evaluation_end_idx,dl.structure_end_idx)
                self.assertEqual(result.excluded_launch_start_idx,-1)

    def test_old_structure_ending_before_launch_is_kept(self):
        df,dl,dn=frame_and_structure();dl.structure_end_idx=119;dl.kline_count=120
        result=analyze_release(df,dl,direction='bullish',momentum=dn)
        self.assertEqual(result.evaluation_end_idx,119)
        self.assertEqual(result.excluded_launch_start_idx,-1)

    def test_short_prelaunch_prefix_is_unknown_not_third_release(self):
        df,dl,dn=frame_and_structure(prior=8)
        result=analyze_release(df,dl,direction='bullish',momentum=dn)
        self.assertTrue(result.pending)
        self.assertFalse(result.passed)

    def test_invalid_launch_count_is_rejected(self):
        df,dl,dn=frame_and_structure()
        for count in (0,4,True):
            with self.subTest(count=count),self.assertRaises(ValueError):
                analyze_release(df,dl,direction='bullish',momentum=replace(dn,merged_count=count))

    def test_mean_reversion_proxy_cannot_clear_release_evidence(self):
        df,dl,dn=frame_and_structure()
        # The historical discount is allowed to keep its diagnostic grade,
        # but it must not authorize a reset without actual phase evidence.
        df.loc[df.index[80:105],'Close']=10.18
        result=analyze_release(df,dl,direction='bullish',momentum=dn)
        self.assertTrue(result.release_evidence_required)
        self.assertIn('不能证明释放已重置',result.release_evidence_reason)

    def test_full_pipeline_passes_observed_DN_to_release_once(self):
        df,dl,dn=frame_and_structure()
        pt=PlatformResult(resistance_score=GradeScore.A,score=GradeScore.A,
            resistance_zone_low=10.,resistance_zone_high=10.1,resistance_price=10.05)
        with patch('core.analyzer.scorer.analyze_structure',return_value=dl), \
             patch('core.analyzer.scorer.analyze_platform',return_value=pt), \
             patch('core.analyzer.scorer.analyze_contour',return_value=ContourResult(pending=False)), \
             patch('core.analyzer.scorer.analyze_squeeze',return_value=SqueezeResult(pending=True)), \
             patch('core.analyzer.scorer.analyze_momentum',return_value=dn), \
             patch('core.analyzer.scorer.analyze_release',wraps=analyze_release) as release:
            card=run_full_analysis(df,market='us',direction='long')
        release.assert_called_once()
        self.assertIs(release.call_args.kwargs['momentum'],dn)
        self.assertEqual(card.sf_result.evaluation_end_idx,119)


if __name__=='__main__':unittest.main()
