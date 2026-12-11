"""Generic context-review fixtures; no real model generation or semantic certification."""
import copy,json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tests import test_video_model as base, test_video_contract as generic


class VideoContextTests(TestCase):
    setUp=base.VideoModelTests.setUp
    binding=generic.VideoContractTests.binding
    check=generic.VideoContractTests.check

    def prepare(self,kind='course_video'):
        generic.VideoContractTests.prepare(self,kind)
        texts=['假设目前只能看到这一段。','当前基础特征已满足。','这一段已经出现变化。','后面最好再等待稳定调整。','之后可能还需要额外确认。','可以先加入观察清单并设置提示。','收到提示后仍要复核全部条件。','条件符合后才考虑提交执行。']
        self.bundle['transcript']['segments']=[{'source_line':i+1,'start':i+1.,'end':i+1.5,'text':t} for i,t in enumerate(texts)]
        self.path.write_text(json.dumps(self.bundle,ensure_ascii=False));self.job=self.q.enqueue(self.video,self.path)
        out=self.root/('context-preview-'+kind);out.mkdir(exist_ok=True)
        with patch('web.services.video_model.requests.Session') as transport:
            _,self.supplied=self.q.payload(self.job,self.q.settings(),out);transport.assert_not_called()

    def proposal(self):
        p=base.VideoModelTests.proposal(self)
        for group in ('valuable_views','gt_candidates'):
            item=p[group][0];item.update(source_lines=list(range(1,9)),quote_bindings=[self.binding(i) for i in range(1,9)],exact_source_quotes=[self.binding(i)['quote'] for i in range(1,9)],reasoning_context={'start_line':1,'end_line':8,'example_background':'同一教学假设中的关注及后续条件计划','background_quote_bindings':[self.binding(1)]},applicable_stage='watch',stage_quote_bindings=[self.binding(6)],context_review_status='pending',unresolved_conditions=[],review_questions=[],conditions=[{'statement':'已经发生变化','state':'observed','modality':'descriptive','original_modality_quote':self.binding(3)['quote'],'quote_bindings':[self.binding(3)],'frame_ids':[]},{'statement':'未来最好有稳定调整','state':'pending','modality':'recommended','original_modality_quote':'最好','quote_bindings':[self.binding(4)],'frame_ids':[]},{'statement':'可能需要额外确认','state':'pending','modality':'possible','original_modality_quote':'可能','quote_bindings':[self.binding(5)],'frame_ids':[]}])
        p['valuable_views'][0]['claim']='假设背景下先观察；未来调整为建议，预警后还需完整条件复核'
        p['gt_candidates'][0].update(utterance_role='conditional_plan',teacher_reason_candidate='关注不等于开仓许可',action_state='watch',possible_verdict='unknown')
        p['software_proposals']=[{'proposal':'材料建议设置提示','basis_view_indices':[0],'teacher_confirmed':False,'implementation_verified':False,'origin_kind':'source_suggestion','source_quote_bindings':[self.binding(6)]},{'proposal':'工程上考虑增加复核界面','basis_view_indices':[0],'teacher_confirmed':False,'implementation_verified':False,'origin_kind':'engineering_suggestion','source_quote_bindings':[]}]
        return p

    def test_multi_source_preserves_same_example_plan_recommended_future_and_stage(self):
        for kind in ('course_video','weekly_video','daily_video'):
            self.prepare(kind);p=self.proposal();r=self.check(p)
            self.assertTrue(r['citation_check_pass'],r['errors']);self.assertFalse(r['context_review']['accepted_as_complete_rule'])
            c=p['gt_candidates'][0]['conditions'];self.assertEqual((c[1]['state'],c[1]['modality']),('pending','recommended'))
            self.assertEqual(p['gt_candidates'][0]['possible_verdict'],'unknown')

    def test_cross_segment_omission_shows_all_intervening_lines_without_keyword_guessing(self):
        self.prepare();p=self.proposal();v=p['valuable_views'][0]
        v.update(quote_bindings=[self.binding(1),self.binding(2),self.binding(6)],exact_source_quotes=[self.binding(i)['quote'] for i in (1,2,6)],conditions=[])
        r=self.check(p);self.assertTrue(r['citation_check_pass'])
        report=r['context_review']['items'][0];self.assertEqual(report['unquoted_source_lines'],[3,4,5,7,8]);self.assertEqual(len(report['source_segments']),8);self.assertFalse(report['accepted_as_complete_rule'])
        # Any intervening words trigger the same structural prompt, not a semantic detector.
        changed=copy.deepcopy(self.supplied);changed['segments'][3]['text']='无关材料也一样列给人审阅。'
        from web.services.video_contract import context_review_report
        self.assertEqual(context_review_report(p,changed)['items'][0]['unquoted_source_lines'],[3,4,5,7,8])

    def test_span_cannot_exclude_cited_context_or_use_invalid_endpoints(self):
        self.prepare()
        for start,end in ((2,6),(8,1),(1,99)):
            p=self.proposal();p['valuable_views'][0]['reasoning_context'].update(start_line=start,end_line=end)
            self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();p['valuable_views'][0]['reasoning_context']=None;self.assertFalse(self.check(p)['citation_check_pass'])

    def test_modality_binding_missing_wrong_or_unknown_without_question_is_rejected(self):
        self.prepare()
        for quote in (None,'必须','没有出现在原文中的建议'):
            p=self.proposal();p['valuable_views'][0]['conditions'][1]['original_modality_quote']=quote
            self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();c=p['valuable_views'][0]['conditions'][1];c.update(modality='unknown',original_modality_quote=None)
        self.assertFalse(self.check(p)['citation_check_pass']);p['valuable_views'][0]['review_questions']=['原模态不清，待听审'];self.assertTrue(self.check(p)['citation_check_pass'])

    def test_field_checks_cannot_certify_modal_or_temporal_interpretation(self):
        self.prepare();p=self.proposal();c=p['valuable_views'][0]['conditions'][1];c.update(modality='required',state='observed')
        # Exact wording still present: semantic contradiction must remain a human review task.
        r=self.check(p);self.assertTrue(r['citation_check_pass']);self.assertFalse(r['overall_semantic_acceptance']);self.assertFalse(r['context_review']['accepted_as_complete_rule']);self.assertEqual(r['context_review']['items'][0]['review_status'],'pending')

    def test_watch_and_post_alert_review_are_not_entry_permission(self):
        self.prepare();p=self.proposal();g=p['gt_candidates'][0]
        g.update(applicable_stage='post_alert_review',stage_quote_bindings=[self.binding(7)],action_state='wait')
        self.assertTrue(self.check(p)['citation_check_pass']);self.assertEqual(g['possible_verdict'],'unknown')
        g['possible_verdict']='allow';self.assertFalse(self.check(p)['citation_check_pass'])
        g['possible_verdict']='unknown';g['applicable_stage']='buy_immediately';self.assertFalse(self.check(p)['citation_check_pass'])
        g['applicable_stage']='entry';g['stage_quote_bindings']=[];self.assertFalse(self.check(p)['citation_check_pass'])

    def test_no_self_certification_and_unknown_conditions_remain_unresolved(self):
        self.prepare();p=self.proposal();v=p['valuable_views'][0];v['context_review_status']='complete';self.assertFalse(self.check(p)['citation_check_pass'])
        v['context_review_status']='pending';v['conditions'][1].update(state='unknown');v['review_questions']=['条件状态待核']
        self.assertFalse(self.check(p)['citation_check_pass']);v['unresolved_conditions']=['调整状态待核'];self.assertTrue(self.check(p)['citation_check_pass'])

    def test_software_source_suggestion_requires_source_quotes_and_origin(self):
        self.prepare();p=self.proposal();p['software_proposals'][0]['source_quote_bindings']=[];self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();p['software_proposals'][1]['origin_kind']='teacher_confirmed';self.assertFalse(self.check(p)['citation_check_pass'])
        p=self.proposal();p['software_proposals'][0]['source_quote_bindings']=[{'source_line':6,'quote':'工程自行新增'}];self.assertFalse(self.check(p)['citation_check_pass'])

    def test_read_only_report_retains_legacy_response_without_recertification(self):
        self.prepare();p=self.proposal();out=self.root/'legacy-artifact';out.mkdir();(out/'input-bundle.json').write_text(json.dumps(self.bundle,ensure_ascii=False));(out/'proposal.json').write_text(json.dumps(p,ensure_ascii=False))
        with self.s.connect() as c:c.execute("UPDATE model_jobs SET artifact_dir=?,status='completed_pending_review',attempts=1 WHERE id=?",(str(out),self.job['id']))
        before={f.name:f.read_bytes() for f in out.iterdir()};r=self.q.context_review(self.job['id'])
        self.assertEqual(r['attempts'],1);self.assertEqual(before,{f.name:f.read_bytes() for f in out.iterdir()});self.assertFalse(r['accepted_as_complete_rule'])
        for group in ('valuable_views','gt_candidates'):
            for item in p[group]:item.pop('reasoning_context')
        (out/'proposal.json').write_text(json.dumps(p,ensure_ascii=False));r=self.q.context_review(self.job['id']);self.assertEqual(r['items'][0]['span_origin'],'inferred_from_legacy_citations_only');self.assertEqual(len(r['items'][0]['source_segments']),8);self.assertEqual(len(r['available_source_segments']),8)

    def test_context_api_refuses_changed_frozen_source(self):
        self.prepare();out=self.root/'bad-artifact';out.mkdir();(out/'input-bundle.json').write_text('{}')
        with self.s.connect() as c:c.execute("UPDATE model_jobs SET artifact_dir=? WHERE id=?",(str(out),self.job['id']))
        with self.assertRaisesRegex(ValueError,'指纹'):self.q.context_review(self.job['id'])
