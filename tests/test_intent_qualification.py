"""Manual research qualification and withdrawal; no teacher truth or auto-entry."""
import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
import test_intent_research as fixtures
from core.intent import policy
class QualificationTests(unittest.TestCase):
    setUp=fixtures.IntentTests.setUp;tearDown=fixtures.IntentTests.tearDown
    create=fixtures.IntentTests.create;bound=fixtures.IntentTests.bound;command=fixtures.IntentTests.command
    event=fixtures.IntentTests.event;setup_key=fixtures.IntentTests.setup_key;criteria=fixtures.IntentTests.criteria;review=fixtures.IntentTests.review
    def test_all_four_distinct_condition_chains(self):
        forms={'breakout':{'ty','startup'},'retest_ty':{'prior_breakout','noticeable_run','return','ty','startup'},'retest_reaction':{'prior_breakout','noticeable_run','return','reaction'},'poc_lean':{'prior_breakout','limited_run','lean','ty','startup'}}
        for form,expected in forms.items():
            self.create('concentration' if form=='poc_lean' else 'key_level',form)
            names={r['id'] for r in self.c['required']}
            self.assertTrue(expected<=names)
            if form=='retest_reaction':self.assertNotIn('ty',names)
            if form=='poc_lean':self.assertNotIn('key_tests',names);self.assertIn('profile_quality',names);self.assertNotIn('noticeable_run',names)
    def test_time_unknown_is_not_research_qualified(self):
        self.create();self.setup_key();self.command('reviews',{'reviewer':'engineer','criteria':self.criteria()})
        self.assertEqual(self.c['decision']['recognition'],'pass')
        self.assertEqual(self.c['decision']['technical_status'],'REVIEW')
        self.command('evaluate',{'save_watch':True},422)
        self.review();self.assertEqual(self.c['decision']['technical_status'],'ELIGIBLE')
        self.assertFalse(self.c['decision']['risk_plan_interface']['plan_ready'])
        self.assertFalse(self.c['decision']['trade_alert_eligible'])
    def test_withdraw_and_reapproval_never_revive_prior_watch(self):
        self.create();self.setup_key();self.review();self.command('evaluate',{'save_watch':True});watch_id=self.c['history'][-1]['id']
        stale=self.bound()
        self.command('reviews',{'reviewer':'engineer','action':'withdraw','withdraw_reason':'撤回质量判断'})
        self.assertEqual(self.c['decision']['technical_status'],'REVIEW');self.assertFalse(self.c['history'][-1]['effective'])
        self.review();self.assertEqual(self.c['decision']['technical_status'],'ELIGIBLE')
        self.assertFalse(next(h for h in self.c['history'] if h['id']==watch_id)['effective'])
        r=self.client.post(self.base+'/'+self.c['id']+'/evaluate',json=stale|{'save_watch':True});self.assertEqual(r.status_code,409)
    def test_timing_cannot_be_backdated_or_future(self):
        self.create();self.setup_key();t=datetime.now(timezone.utc)
        for available,decision in [(t-timedelta(days=2),t),(t,t+timedelta(days=1)),(t,t-timedelta(hours=1))]:
            self.command('reviews',{'reviewer':'engineer','criteria':[],'timing':{'state':'pass','evidence_available_at':available.isoformat(),'decision_at':decision.isoformat(),'source':'工程','reason':'人工时间'}},422)
    def test_poc_visual_source_does_not_grant_permission(self):
        self.create('concentration','poc_lean','experienced_visual')
        self.assertIn('profile_quality',{r['id'] for r in self.c['required']})
        self.assertIn('尚未导入规范逐笔',self.c['decision']['missing_evidence'])
        self.event('structure',0,17);self.event('concentration',2,17,price_low=99,price_high=101);self.event('breakout',18,18);self.event('run',19,20);self.event('lean',25,25);self.event('ty',26,29);self.event('startup',30,30)
        self.review(status=422);self.assertFalse(self.c['decision']['research_watch_eligible'])
    def test_branch_conditions_and_empty_pass_references_rejected(self):
        self.create();self.setup_key();cs=self.criteria();cs[0]['event_refs']=[];self.review(cs,422)
        self.create('concentration','breakout','experienced_visual');self.event('structure',0,24)
        self.command('reviews',{'reviewer':'engineer','criteria':[{'criterion':'key_tests','state':'unknown','event_refs':[],'reason':'不属于分支','source_rule':'INT-SLIDE-03'}]},422)
    def test_explicit_time_failure_blocks_and_preserves_history(self):
        self.create();self.setup_key();self.review();self.command('evaluate',{'save_watch':True})
        t=datetime.now(timezone.utc).isoformat();self.command('reviews',{'reviewer':'engineer','criteria':[],'timing':{'state':'fail','evidence_available_at':self.c['created_at'],'decision_at':t,'source':'工程时间','reason':'证据不足'}})
        self.assertEqual(self.c['decision']['technical_status'],'REJECT');self.assertFalse(self.c['history'][-1]['effective'])
    def test_pending_action_is_WAIT_not_rejection(self):
        self.create(entry='breakout');self.setup_key();cs=self.criteria()
        next(c for c in cs if c['criterion']=='startup')['state']='not_yet'
        self.review(cs);self.assertEqual(self.c['decision']['technical_status'],'WAIT')
        self.assertFalse(self.c['decision']['research_watch_eligible'])

    def test_policy_revision_cannot_inherit_old_approval(self):
        self.create();self.setup_key();self.review()
        with patch.object(policy,'POLICY_VERSION','future-version'):
            current=self.client.get(self.base+'/'+self.c['id']).json();self.assertFalse(current['decision']['research_watch_eligible']);self.assertTrue(current['decision']['stale_issues'])
if __name__=='__main__':unittest.main()
