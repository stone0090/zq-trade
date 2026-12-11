"""Generic multi-source contract fixtures; no model, audio or teacher GT claims."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from tests import test_video_model as fixtures


class VideoContractTests(unittest.TestCase):
    setUp=fixtures.VideoModelTests.setUp

    def prepare(self,kind='course_video'):
        row=self.s.submit(['https://example.com/'+kind+'.mov'],kind)[0];self.video=row['id']
        self.s.update(self.video,stage='analyzed',sha256='engineering-sha',path=str(self.root/'source.mov'),duration=10.,start=0.,end=10.,analysis_dir=str(self.path.parent))
        texts=['到达指定位置时发送价格提示。','收到提示后由操作人手动修改订单。','当前已出现第一阶段变化。','后续还需要等待稳定条件。','图中展示的是事后已经发生的走势。','材料报告现在允许执行该交易。']
        self.bundle['transcript']['segments']=[{'source_line':i+1,'start':i+1.,'end':i+1.5,'text':t} for i,t in enumerate(texts)]
        self.path.write_text(json.dumps(self.bundle,ensure_ascii=False));self.job=self.q.enqueue(self.video,self.path)
        out=self.root/('preview-'+kind);out.mkdir(exist_ok=True)
        with patch('web.services.video_model.requests.Session') as transport:
            _,self.supplied=self.q.payload(self.job,self.q.settings(),out);transport.assert_not_called()
        return texts

    def binding(self,line):return {'source_line':line,'quote':self.supplied['segments'][line-1]['text']}

    def proposal(self):
        first=fixtures.VideoModelTests.proposal(self)
        v=first['valuable_views'][0];v.update(claim='价格提示与人的修改动作分开记录',source_lines=[1],exact_source_quotes=[self.binding(1)['quote']],quote_bindings=[self.binding(1)])
        action=copy.deepcopy(v);action.update(claim='操作人收到提示后手动修改订单',claim_kind='execution_action',source_lines=[2],exact_source_quotes=[self.binding(2)['quote']],quote_bindings=[self.binding(2)],execution_action={'actor':'human','action':'手动修改订单','trigger':'收到提示','quote_bindings':[self.binding(2)]})
        first['valuable_views'].append(action)
        g=first['gt_candidates'][0];g.update(source_lines=[3,4],source_context='通用条件计划，不是当时交易裁决',exact_source_quotes=[self.binding(3)['quote'],self.binding(4)['quote']],quote_bindings=[self.binding(3),self.binding(4)],conditions=[{'statement':'已发生第一阶段变化','state':'observed','quote_bindings':[self.binding(3)],'frame_ids':[]},{'statement':'还需要等待稳定条件','state':'pending','quote_bindings':[self.binding(4)],'frame_ids':[]}])
        first['software_proposals']=[{'proposal':'研究是否实现自动修改订单的独立工具','basis_view_indices':[1],'teacher_confirmed':False,'implementation_verified':False}]
        for group in ('valuable_views','gt_candidates'):
            for item in first[group]:
                item.update(reasoning_context={'start_line':1,'end_line':6,'example_background':'通用示例完整语境','background_quote_bindings':[self.binding(1)]},applicable_stage='unknown',stage_quote_bindings=[],unresolved_conditions=[],context_review_status='pending',review_questions=['阶段含义待原材料核对'])
                for c in item['conditions']:c.update(modality='descriptive',original_modality_quote=c['quote_bindings'][0]['quote'])
        for item in first['software_proposals']:item.update(origin_kind='engineering_suggestion',source_quote_bindings=[])
        return first

    def check(self,p):return self.q.validate(self.job,p,self.supplied)

    def test_course_weekly_daily_have_valid_separate_knowledge_action_and_phases(self):
        for kind in ('course_video','weekly_video','daily_video'):
            self.prepare(kind);r=self.check(self.proposal())
            self.assertTrue(r['citation_check_pass'],r['errors']);self.assertFalse(r['overall_semantic_acceptance']);self.assertEqual(r['qualified_GT_count'],0)
            self.assertTrue(all(i['engineering_check_pass'] for i in r['item_checks']['valuable_views']))

    def test_nonactual_verdict_and_status_never_infer_allow_reject_or_wait(self):
        self.prepare()
        for role in ('hypothetical_example','general_rule','conditional_plan','student_quote','unknown'):
            for verdict in ('allow','reject','wait','attention_only'):
                p=self.proposal();p['gt_candidates'][0].update(utterance_role=role,possible_verdict=verdict)
                r=self.check(p);self.assertFalse(r['citation_check_pass']);self.assertFalse(r['item_checks']['gt_candidates'][0]['engineering_check_pass'])
                self.assertTrue(r['item_checks']['valuable_views'][0]['engineering_check_pass'])
        p=self.proposal();p['gt_candidates'][0]['verdict_status']='reported_verdict_pending_review';self.assertFalse(self.check(p)['citation_check_pass'])

    def test_reported_actual_verdict_needs_quotes_and_still_cannot_qualify_gt(self):
        self.prepare('daily_video');p=self.proposal();g=p['gt_candidates'][0]
        g.update(utterance_role='actual_verdict',possible_verdict='allow',verdict_status='reported_verdict_pending_review',source_lines=[6],quote_bindings=[self.binding(6)],exact_source_quotes=[self.binding(6)['quote']],conditions=[])
        self.assertTrue(self.check(p)['citation_check_pass']);self.assertEqual(self.check(p)['qualified_GT_count'],0)
        g['qualified_gt']=True;self.assertFalse(self.check(p)['citation_check_pass'])

    def test_quote_requires_exact_bound_line_even_if_quote_exists_elsewhere_in_item(self):
        self.prepare('weekly_video');p=self.proposal();v=p['valuable_views'][0]
        v.update(source_lines=[1,2],quote_bindings=[{'source_line':1,'quote':self.binding(2)['quote']}],exact_source_quotes=[self.binding(2)['quote']])
        r=self.check(p);self.assertFalse(r['citation_check_pass']);self.assertTrue(any('bound source_line' in e for e in r['errors']))

    def test_cross_segment_claim_lists_separate_quotes_not_invented_join(self):
        self.prepare();p=self.proposal();v=p['valuable_views'][0]
        v.update(source_lines=[1,2],quote_bindings=[self.binding(1),self.binding(2)],exact_source_quotes=[self.binding(1)['quote'],self.binding(2)['quote']])
        self.assertTrue(self.check(p)['citation_check_pass'])
        v['exact_source_quotes']=[' '.join(v['exact_source_quotes'])];self.assertFalse(self.check(p)['citation_check_pass'])
        v['quote_bindings'][0]['source_line']=99;self.assertFalse(self.check(p)['citation_check_pass'])

    def test_phase_without_evidence_stays_unknown_and_explicitly_awaits_review(self):
        self.prepare();p=self.proposal();c=p['gt_candidates'][0]['conditions'][1];c['quote_bindings']=[];c.update(modality='unknown',original_modality_quote=None);p['gt_candidates'][0]['review_questions']=[];p['gt_candidates'][0]['unresolved_conditions']=['条件状态待核']
        self.assertFalse(self.check(p)['citation_check_pass'])
        c['state']='unknown';self.assertFalse(self.check(p)['citation_check_pass'])
        p['gt_candidates'][0]['review_questions']=['缺少条件状态证据，待查原材料'];self.assertTrue(self.check(p)['citation_check_pass'])
        c.update(state='retrospective',quote_bindings=[self.binding(5)]);p['gt_candidates'][0]['source_lines'].append(5)
        self.assertTrue(self.check(p)['citation_check_pass'])

    def test_software_proposal_cannot_be_teacher_action_or_verified_implementation(self):
        self.prepare('weekly_video');p=self.proposal();p['valuable_views'][1]['execution_action']['actor']='software_automation'
        self.assertFalse(self.check(p)['citation_check_pass'])
        for key in ('teacher_confirmed','implementation_verified'):
            p=self.proposal();p['software_proposals'][0][key]=True;self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();p['software_proposals'][0]['basis_view_indices']=[99];self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();p['valuable_views'][1]['claim_kind']='rule';self.assertFalse(self.check(p)['citation_check_pass'])

    def test_schema_policy_and_version_are_checked_with_parent_object_fields(self):
        self.prepare();p=self.proposal();del p['gt_candidates'][0]['quote_bindings'];self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();schema=json.loads(Path('web/schemas/video_extraction_v2.json').read_text());r=self.q.validate(self.job,p,self.supplied,schema)
        self.assertFalse(r['citation_check_pass']);self.assertIn('output schema version mismatch',r['errors'])

    def test_period_quote_has_individual_asr_binding_or_separate_visual_label(self):
        self.prepare();p=self.proposal();g=p['gt_candidates'][0]
        # Generic engineering label; citation validation does not certify its meaning.
        g['timeframe']='1h';g['timeframe_evidence']={'quote':self.binding(3)['quote'],'source_lines':[3],'frame_ids':[],'quote_bindings':[self.binding(3)],'quote_kind':'asr_quote'}
        self.assertTrue(self.check(p)['citation_check_pass'])
        g['timeframe_evidence']['quote_bindings']=[self.binding(4)]
        self.assertFalse(self.check(p)['citation_check_pass'])
        g['frame_ids']=[0];g['timeframe_evidence']={'quote':'1h','source_lines':[],'frame_ids':[0],'quote_bindings':[],'quote_kind':'visual_label'}
        self.assertTrue(self.check(p)['citation_check_pass'])
        g['timeframe_evidence']['source_lines']=[3];self.assertFalse(self.check(p)['citation_check_pass'])
