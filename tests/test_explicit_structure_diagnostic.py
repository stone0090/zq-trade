"""Conditional geometry, shared component recomputation and no entry promotion."""
import copy
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from core.analyzer.structure import measure_explicit_structure
from core.analyzer.scorer import diagnose_structure_span
from core.types import AnalyzerConfig, GradeScore, PlatformResult
from tests import test_scan_evidence_m30 as fixtures
from web.services.scan_evidence import fuse_scan


def frame():
    close = 10 + np.sin(np.arange(160)/8)*.7
    return pd.DataFrame(dict(Open=close-.02, High=close+.15, Low=close-.15,
                             Close=close, Volume=100.),
                        index=pd.date_range('2026-01-01', periods=160, freq='h'))


class ExplicitStructureTests(unittest.TestCase):
    def test_fixed_range_is_not_shortened_to_five_percent(self):
        df=frame()
        result=measure_explicit_structure(df,10,149)
        self.assertEqual(result.kline_count,140)
        self.assertGreater(result.range_pct,AnalyzerConfig().dl_max_range_pct)
        self.assertEqual((result.structure_start_idx,result.structure_end_idx),(10,149))
        self.assertEqual(result.score,GradeScore.S)
        self.assertIn('语义未验证',''.join(result.reasoning))

    def test_short_valid_range_remains_short(self):
        result=measure_explicit_structure(frame(),70,139)
        self.assertEqual(result.kline_count,70)
        self.assertEqual(result.score,GradeScore.C)
        self.assertFalse(result.passed)

    def test_invalid_positions_never_reindex_or_clamp(self):
        for start,end in [(True,100),(1.,100),(-1,100),(20,19),(0,160),(0,8)]:
            with self.subTest(start=start,end=end),self.assertRaises(ValueError):
                measure_explicit_structure(frame(),start,end)

    def test_incomplete_or_unordered_input_is_not_cleaned(self):
        for mutation in ('nan','inf','duplicate','reverse','invalid_high','negative_volume'):
            df=frame()
            if mutation=='nan':df.iloc[3,0]=np.nan
            elif mutation=='inf':df.iloc[3,0]=np.inf
            elif mutation=='duplicate':df.index=pd.DatetimeIndex([df.index[0]]*len(df))
            elif mutation=='reverse':df=df.iloc[::-1]
            elif mutation=='invalid_high':df.iloc[3,1]=.1
            else:df.iloc[3,4]=-1
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                diagnose_structure_span(df,10,149,market='us',direction='long')

    def test_no_automatic_picker_refinement_or_position_called(self):
        df=frame();df.attrs={'frozen_input':'retained'};before=df.copy(deep=True)
        with patch('core.analyzer.scorer.analyze_structure',side_effect=AssertionError('picker')), \
             patch('core.analyzer.scorer._refine_dl_from_pt',side_effect=AssertionError('refine')), \
             patch('core.analyzer.scorer._finalize_card',side_effect=AssertionError('position')):
            output=diagnose_structure_span(df,10,149,market='us',direction='long')
        self.assertEqual((output['start_idx'],output['end_idx']),(10,149))
        self.assertIsNone(output['position_recommendation'])
        self.assertFalse(output['notification_eligible'])
        self.assertFalse(output['independent_structure_verified'])
        pd.testing.assert_frame_equal(df,before)
        self.assertEqual(df.attrs,{'frozen_input':'retained'})

    def test_downstream_components_receive_one_fixed_structure(self):
        from core.analyzer import scorer
        df=frame()
        pt=PlatformResult(resistance_score=GradeScore.A,score=GradeScore.A,
            resistance_price=10.7,resistance_zone_high=10.8,resistance_zone_low=10.6)
        with patch.object(scorer,'analyze_platform',return_value=pt) as platform, \
             patch.object(scorer,'analyze_contour',wraps=scorer.analyze_contour) as contour, \
             patch.object(scorer,'analyze_squeeze',wraps=scorer.analyze_squeeze) as squeeze, \
             patch.object(scorer,'analyze_momentum',wraps=scorer.analyze_momentum) as momentum, \
             patch.object(scorer,'analyze_release',wraps=scorer.analyze_release) as release:
            output=diagnose_structure_span(df,10,149,market='us',direction='long')
        dl=platform.call_args.args[1]
        for component in (platform,contour,squeeze,momentum,release):
            component.assert_called_once()
            self.assertIs(component.call_args.args[1],dl)
        self.assertEqual((dl.structure_start_idx,dl.structure_end_idx,dl.kline_count),(10,149,140))
        self.assertEqual(set(output['conditional_grades']),
                         {'dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'})

    def test_unsupported_direction_is_not_guessed(self):
        for direction in ('unknown','auto',None):
            with self.subTest(direction=direction),self.assertRaises(ValueError):
                diagnose_structure_span(frame(),10,149,market='us',direction=direction)


class FusionStructureTests(unittest.TestCase):
    def setUp(self):
        self.helper=fixtures.EvidenceTests();self.helper.setUp()
        self.addCleanup(self.helper.doCleanups)

    def test_valid_bound_range_is_recomputed_without_copying_rule_results(self):
        result,public,answer,directory=self.helper.bundle()
        result['score_card']['dl_result']={'kline_count':58,'score':'C'}
        original=copy.deepcopy(result)
        output=fuse_scan(result,public,answer,directory)
        diagnostic=output['score_card']['joint_judgement']['structure_diagnostic']
        self.assertEqual(diagnostic['status'],'conditional_components_computed')
        self.assertEqual(diagnostic['structure_count'],90)
        self.assertEqual(diagnostic['components']['dl_result']['kline_count'],90)
        self.assertEqual(diagnostic['conditional_grades']['dl_grade'],'S')
        self.assertEqual(diagnostic['input_sha256'],public['input_sha256'])
        self.assertEqual(output['score_card']['dl_result']['kline_count'],58)
        self.assertEqual(output['grades'],original['grades'])
        self.assertFalse(output['decision']['alert']['eligible'])
        self.assertEqual(result,original)

    def test_bad_binding_does_not_compute_components(self):
        result,public,answer,directory=self.helper.bundle();answer['task_id']='wrong'
        with patch('core.analyzer.scorer.diagnose_structure_span',side_effect=AssertionError('called')):
            output=fuse_scan(result,public,answer,directory)
        self.assertEqual(output['score_card']['joint_judgement']['structure_diagnostic']['reason'],
                         'missing_validated_structure_span')

    def test_invalid_timestamps_preserve_original_unknown_instead_of_crashing(self):
        from web.services.scan_joint_m29.contract import sha
        result,public,answer,directory=self.helper.bundle()
        for i,bar in enumerate(public['bars']):bar['source_time']=f'invalid-clock-{i:04d}'
        public['decision_cutoff']='invalid-clock-9999'
        public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
        answer.update(input_sha256=public['input_sha256'],decision_cutoff=public['decision_cutoff'])
        output=fuse_scan(result,public,answer,directory)
        diagnostic=output['score_card']['joint_judgement']['structure_diagnostic']
        self.assertEqual(diagnostic['status'],'not_evaluated')
        self.assertEqual(diagnostic['reason'],'invalid_diagnostic_input')
        self.assertEqual(output['score_card']['joint_judgement']['decision'],'UNKNOWN')

    def test_cross_DST_input_keeps_exchange_local_bar_identity(self):
        from web.services.scan_joint_m29.contract import sha
        result,public,answer,directory=self.helper.bundle()
        times=pd.date_range('2026-10-30',periods=104,freq='h',tz='America/New_York')
        for bar,stamp in zip(public['bars'],times):bar['source_time']=stamp.isoformat()
        public.update(timezone='America/New_York',decision_cutoff=times[-1].isoformat())
        public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
        answer.update(timezone=public['timezone'],decision_cutoff=public['decision_cutoff'],
                      input_sha256=public['input_sha256'])
        output=fuse_scan(result,public,answer,directory)
        diagnostic=output['score_card']['joint_judgement']['structure_diagnostic']
        self.assertEqual(diagnostic['status'],'conditional_components_computed')
        self.assertEqual(diagnostic['structure_count'],90)
        self.assertEqual(diagnostic['start_time'],times[0].isoformat())
        self.assertEqual(diagnostic['end_time'],times[89].isoformat())

    def test_short_direction_does_not_enter_long_diagnostic(self):
        from web.services.scan_joint_m29.contract import sha
        result,public,answer,directory=self.helper.bundle()
        public['direction']='short'
        public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
        answer.update(direction='short',input_sha256=public['input_sha256'])
        with patch('core.analyzer.scorer.diagnose_structure_span',side_effect=AssertionError('long path')):
            output=fuse_scan(result,public,answer,directory)
        self.assertEqual(output['score_card']['joint_judgement']['structure_diagnostic']['reason'],
                         'unsupported_mode_direction_or_branch')


if __name__=='__main__':unittest.main()
