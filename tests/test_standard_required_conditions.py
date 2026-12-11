"""Source-verified standard veto; do not change dimension grades or SF rules."""
import copy,itertools,sys,unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.types import ScoreCard,StructureResult,PlatformResult,ContourResult,ReleaseResult,SqueezeResult,MomentumResult,GradeScore,ReleaseLevel
from core.decision import legacy_analysis_position,standard_analysis_position,STANDARD_ANALYSIS_VERSION,decision_for_result
from core.analyzer.scorer import run_full_analysis
from web.services.analysis_contract import AnalysisResult


def qualified_card():
    return ScoreCard(total_klines=101,
        dl_result=StructureResult(score=GradeScore.S,passed=True,kline_count=100),
        pt_result=PlatformResult(score=GradeScore.A,passed=True,resistance_score=GradeScore.A),
        lk_result=ContourResult(score=GradeScore.S,passed=True),
        sf_result=ReleaseResult(score=ReleaseLevel.FIRST,passed=True),
        ty_result=SqueezeResult(score=GradeScore.A,passed=True,pending=False,
            squeeze_start_idx=96,squeeze_end_idx=99,squeeze_length=4),
        dn_result=MomentumResult(score=GradeScore.S,passed=True,pending=False,
            direction='bullish',trigger_idx=100,merged_count=1))

class StandardRequiredTests(unittest.TestCase):
    def test_each_required_C_blocks_open_without_changing_grades(self):
        for dim in ('dl','pt','lk','ty','dn'):
            with self.subTest(dim=dim):
                card=qualified_card();result=getattr(card,dim+'_result');result.score=GradeScore.C;result.passed=False
                self.assertEqual(standard_analysis_position(card)[0],'不做')
                self.assertEqual(result.score,GradeScore.C)
                self.assertIn(dim.upper()+'=C',standard_analysis_position(card)[1])
        card=qualified_card();card.lk_result.score=GradeScore.C
        self.assertEqual(legacy_analysis_position(card)[0],'0.5R')

    def test_missing_and_pending_never_auto_satisfy(self):
        for dim in ('dl','pt','lk','sf','ty','dn'):
            with self.subTest(dim=dim):
                card=qualified_card();setattr(card,dim+'_result',None)
                self.assertEqual(standard_analysis_position(card)[0],'等待')
        for dim in ('lk','sf','ty','dn'):
            card=qualified_card();getattr(card,dim+'_result').pending=True
            self.assertEqual(standard_analysis_position(card)[0],'等待')

    def test_complete_grade_combinations_preserve_legacy_and_guard_current_risk(self):
        changed=0
        for dl,pt,lk,sf,ty,dn in itertools.product([GradeScore.S,GradeScore.C],list(GradeScore),list(GradeScore),list(ReleaseLevel),list(GradeScore),list(GradeScore)):
            card=qualified_card()
            for dim,score in [('dl',dl),('pt',pt),('lk',lk),('ty',ty),('dn',dn)]:
                result=getattr(card,dim+'_result');result.score=score;result.passed=score!=GradeScore.C
            card.sf_result.score=sf
            old=legacy_analysis_position(card)[0];new=standard_analysis_position(card)[0]
            if GradeScore.C in [dl,pt,lk,ty,dn]:
                self.assertEqual(new,'不做')
            elif sf == ReleaseLevel.SECOND:self.assertEqual(new,'等待')
            elif old == '0.5R':self.assertEqual(new,'等待')
            else:self.assertEqual(new,old)
            if new!=old:
                self.assertTrue(GradeScore.C in [dl,pt,lk,ty,dn] or sf==ReleaseLevel.SECOND or old=='0.5R');changed+=1
        self.assertGreater(changed,0)

    def test_fresh_backend_cannot_grant_half_risk_or_bypass_full_grade_filter(self):
        grades=dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),('S','B','S','1st','A','S')))
        for advice in ('1R','0.5R'):
            raw={'grades':grades,'score_card':{},'position_size':advice,'engine':'vision_stub'}
            self.assertEqual(decision_for_result(raw)['analysis']['recommendation'],'等待')
            self.assertEqual(decision_for_result(raw,historical=True)['analysis']['recommendation'],advice)
        raw={'grades':{**grades,'pt_grade':'A'},'score_card':{},'position_size':'0.5R'}
        self.assertEqual(decision_for_result(raw)['analysis']['recommendation'],'等待')
        card=qualified_card();card.pt_result.score=GradeScore.B
        self.assertEqual(legacy_analysis_position(card)[0],'0.5R')
        self.assertEqual(standard_analysis_position(card)[0],'等待')

    def test_SF_second_requires_review_third_still_blocks(self):
        card=qualified_card();card.sf_result.score=ReleaseLevel.SECOND
        self.assertEqual(standard_analysis_position(card)[0],'等待')
        card.sf_result.score=ReleaseLevel.THIRD
        self.assertEqual(standard_analysis_position(card)[0],'不做')
        card=qualified_card();self.assertEqual(standard_analysis_position(card)[0],'1R')

    def test_result_boundary_rejects_backend_C_and_unknown_open_advice(self):
        grades=dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),('S','A','S','2nd','A','S')))
        def validate(g):return AnalysisResult.model_validate({'direction':'long','score_card':{},'grades':g,'position_size':'0.5R','market':'us','last_price':100,'last_data_time':'2026-10-02 15:30:00'})
        result=validate(grades);self.assertEqual(result.position_size,'等待')
        self.assertEqual(result.decision['analysis']['strategy_version'],STANDARD_ANALYSIS_VERSION)
        for dim in ('dl','pt','lk','ty','dn'):
            changed={**grades,dim+'_grade':'C'};r=validate(changed)
            self.assertEqual(r.position_size,'不做');self.assertEqual(r.score_card['position_size'],'不做')
            self.assertFalse(r.decision['alert']['eligible'])
        for dim in ('dl','pt','lk','sf','ty','dn'):
            self.assertEqual(validate({**grades,dim+'_grade':None}).position_size,'等待')

    def test_new_model_result_cannot_bypass_using_missing_or_legacy_version(self):
        for version in (None,'legacy-analysis-position-v1'):
            for advice in ('1R','0.5R'):
                with self.subTest(version=version,advice=advice):
                    card={} if version is None else {'analysis_strategy_version':version}
                    r=AnalysisResult.model_validate({'direction':'long','engine':'vision_stub','score_card':card,
                        'grades':dict(zip(('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade'),('S','A','C','1st','A','S'))),
                        'position_size':advice,'market':'us','last_price':100,'last_data_time':'2026-10-02 15:30:00'})
                    self.assertEqual(r.position_size,'不做')
                    self.assertEqual(r.decision['analysis']['qualification_policy_version'],STANDARD_ANALYSIS_VERSION)
                    self.assertFalse(r.decision['alert']['eligible'])
                    raw=r.model_dump();raw['position_size']=advice;raw['score_card']={}
                    self.assertEqual(decision_for_result(raw)['analysis']['recommendation'],'不做')

    def test_orchestrator_handles_LK_C_and_final_active_PT_C(self):
        index=pd.date_range('2026-09-01',periods=120,freq='h')
        df=pd.DataFrame({'Open':100.,'High':102.,'Low':98.,'Close':100.,'Volume':1000.},index=index)
        base=qualified_card();base.dl_result.structure_end_idx=119;base.dl_result.range_high=102;base.dl_result.range_low=98
        base.ty_result.squeeze_start_idx=115;base.ty_result.squeeze_end_idx=118;base.ty_result.squeeze_length=4
        base.dn_result.trigger_idx=119;base.dn_result.direction='bullish'
        base.pt_result.resistance_price=102;base.pt_result.platform_price=102
        for dim in ('lk','pt'):
            with self.subTest(dim=dim):
                card=copy.deepcopy(base)
                if dim=='lk':card.lk_result.score=GradeScore.C;card.lk_result.passed=False
                else:
                    card.pt_result.support_price=98;card.pt_result.support_score=GradeScore.C
                    card.dn_result.direction='bearish'
                with patch('core.analyzer.scorer.analyze_structure',return_value=card.dl_result),patch('core.analyzer.scorer.analyze_platform',return_value=card.pt_result),patch('core.analyzer.scorer.analyze_contour',return_value=card.lk_result),patch('core.analyzer.scorer.analyze_release',return_value=card.sf_result),patch('core.analyzer.scorer.analyze_squeeze',return_value=card.ty_result),patch('core.analyzer.scorer.analyze_momentum',return_value=card.dn_result):
                    if dim == 'pt':
                        # A contradictory backend result is rejected before switching
                        # a long analysis to the support side.
                        with self.assertRaisesRegex(ValueError, '方向'):
                            run_full_analysis(df,symbol='TEST',market='us')
                        continue
                    result=run_full_analysis(df,symbol='TEST',market='us')
                self.assertEqual(getattr(result,dim+'_result').score,GradeScore.C)
                self.assertEqual(result.position_size,'不做')
                self.assertEqual(result.analysis_strategy_version,STANDARD_ANALYSIS_VERSION)

if __name__=='__main__':unittest.main(verbosity=2)
