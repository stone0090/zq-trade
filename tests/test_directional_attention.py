"""Pre-launch attention is separate from observed DN and alert permission."""
import copy,hashlib,json,unittest
from unittest.mock import patch
from core.types import StructureResult,PlatformResult,GradeScore,ReleaseResult,ReleaseLevel,SqueezeResult
from core.serializer import _serialize
from web.services.opportunity_horizon import attention_review,classify

def fixture():
    bars=[dict(id=i,time=f'2026-10-{i//24+1:02d} {i%24:02d}:00:00',Open=10.,High=10.2,Low=9.8,Close=10.,Volume=100.) for i in range(120)]
    dataset={'bars':bars,'cutoff':bars[-1]['time'],'period':'1h'}
    source={'dataset':dataset,'sha256':hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
    pt=PlatformResult(score=GradeScore.A,resistance_score=GradeScore.A,support_score=GradeScore.C,resistance_price=10.2,support_price=9.8)
    card={'analysis_direction':'unknown','dn_result':{'pending':True},'input_evidence':source,
          'dl_result':_serialize(StructureResult(score=GradeScore.S,passed=True,kline_count=120,structure_start_idx=0,structure_end_idx=119)),
          'pt_result':_serialize(pt)}
    grades=dict(dl_grade='S',pt_grade='A',lk_grade='A',sf_grade='待定',ty_grade='A',dn_grade='待定')
    return grades,card

class DirectionalAttentionTests(unittest.TestCase):
    def review(self,g,c,sf=None):
        sf=sf or ReleaseResult(score=ReleaseLevel.FIRST,passed=True)
        with patch('core.analyzer.release.analyze_release',return_value=sf),patch('core.analyzer.squeeze.analyze_squeeze',return_value=SqueezeResult(score=GradeScore.A,passed=True,pending=False)):
            return attention_review(g,c)
    def test_no_dn_can_be_watched_without_fabricating_direction_or_alert(self):
        g,c=fixture();before=copy.deepcopy((g,c));r=self.review(g,c)
        self.assertEqual(r['horizon'],'soon');self.assertEqual(set(r['branches']),{'long'})
        self.assertFalse(r['notification_eligible']);self.assertEqual((g,c),before)
        self.assertEqual(c['analysis_direction'],'unknown');self.assertEqual(g['dn_grade'],'待定')
    def test_use_same_side_pt_instead_of_borrowing_opposite_stronger_grade(self):
        g,c=fixture();c['pt_result'].update(resistance_score='B',support_score='A')
        def release(*args,**kw):
            return ReleaseResult(score=ReleaseLevel.FIRST if kw['direction']=='bullish' else ReleaseLevel.THIRD,passed=kw['direction']=='bullish')
        with patch('core.analyzer.release.analyze_release',side_effect=release),patch('core.analyzer.squeeze.analyze_squeeze',return_value=SqueezeResult(score=GradeScore.A,passed=True,pending=False)):
            r=attention_review(g,c)
        self.assertEqual(r['horizon'],'fortnight');self.assertEqual(r['branches']['long']['grades']['pt_grade'],'B')
        self.assertEqual(r['branches']['short']['horizon'],'other')
    def test_release_qualification_is_not_attention_demotion(self):
        g,c=fixture();r=self.review(g,c,ReleaseResult(score=ReleaseLevel.FIRST,passed=True,release_evidence_required=True))
        self.assertEqual(r['horizon'],'soon');self.assertFalse(r['notification_eligible']);self.assertIn('释放恢复资格待复核',r['reason'])
    def test_platform_recovery_still_blocks_entry_not_attention(self):
        g,c=fixture();c['pt_result'].update(resistance_body_penetrations=1,resistance_post_pen_tests=2)
        r=self.review(g,c);self.assertEqual(r['horizon'],'soon');self.assertFalse(r['notification_eligible']);self.assertIn('平台恢复资格待复核',r['reason'])
        from core.decision import decision_for_result
        c['analysis_direction']='long';g['sf_grade']='1st'
        self.assertFalse(decision_for_result({'score_card':c,'grades':g,'direction':'long'})['alert']['eligible'])
    def test_corrupt_frozen_input_cannot_create_a_watch_branch(self):
        g,c=fixture();c['input_evidence']['dataset']['bars'][0]['Close']=12
        r=self.review(g,c);self.assertEqual(r['horizon'],'other');self.assertFalse(r['branches']);self.assertIn('issue',r)
    def test_observed_direction_keeps_original_classification(self):
        g,c=fixture();c['analysis_direction']='short';g['sf_grade']='1st'
        r=attention_review(g,c);self.assertEqual(r['horizon'],'soon');self.assertFalse(r['branches'])
    def test_selected_structure_identity_must_match_frozen_bars(self):
        g,c=fixture();c['dl_result']['kline_count']=119
        self.assertEqual(self.review(g,c)['horizon'],'other')

    def test_retained_reset_cannot_be_erased_by_conditional_branch(self):
        g,c=fixture();c['release_phase_evidence']={'reset_required':True,'reset_episode_id':'prior-3rd'}
        self.assertEqual(self.review(g,c)['horizon'],'week')
    def test_second_and_third_stages_not_promoted_by_attention_separation(self):
        for level,expected in ((ReleaseLevel.SECOND,'week'),(ReleaseLevel.THIRD,'other')):
            g,c=fixture();self.assertEqual(self.review(g,c,ReleaseResult(score=level,passed=level==ReleaseLevel.SECOND))['horizon'],expected)

    def test_bound_rejection_cannot_be_erased_by_conditional_branch(self):
        g,c=fixture();c['release_phase_evidence']={'input_sha256':c['input_evidence']['sha256'],
            'review_state':'rejected','human_review':{'reviewer':'fixture','source_ref':'synthetic-rejection'}}
        self.assertEqual(self.review(g,c)['horizon'],'other')
