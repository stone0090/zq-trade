"""Specific manual TTP evidence, synthetic observations, no external execution."""
import unittest
from test_holding_research import HoldingTests
from web.services.holding_research import Conflict


class TTPTests(unittest.TestCase):
    setUp=HoldingTests.setUp
    tearDown=HoldingTests.tearDown
    cmd=HoldingTests.cmd
    make=HoldingTests.make
    obs=HoldingTests.obs
    cand=HoldingTests.cand
    review=HoldingTests.review
    execute=HoldingTests.execute

    def assess(self,**kw):
        o=self.s.get(self.lot)['latest_observation']
        d={'observation_id':o['id'],'input_sha256':o['data']['input_sha256'],'cutoff':o['data']['cutoff'],
           'state':'no_suitable','scope_bar_ids':[b['id'] for b in o['data']['bars']],
           'scope_reason':'检查当前0至5号可见段，工程假设该段无完整移动结构；人工声明不是算法判断',
           'considered_points':[],'reviewer':'tester','source':'本次工程观察','note':'合成工程评估，非老师GT',**kw}
        return self.cmd('ttp_assessment',d)['event_id']
    def ttp(self,**kw):
        o=self.s.get(self.lot)['latest_observation']
        return self.cand(obs=o['id'],type='ttp',price=o['data']['ttp_reference'],**kw)
    def test_missing_assessment_generic_true_cannot_enable(self):
        self.obs(high=160);c=self.ttp()
        with self.assertRaises(ValueError):self.review(c)
        self.assertEqual(self.s.get(self.lot)['protection'],90)
    def test_specific_assessment_candidate_review_long_short(self):
        for direction,peak,line in [('long',160,138.4),('short',40,61.6)]:
            self.lot=self.make(direction=direction,initial_stop=90 if direction=='long' else 110)
            b={'id':0,'time':'2026-10-04T01:00:00Z','open':100,'high':max(100,peak),'low':min(100,peak),'close':peak}
            self.obs(bars=[b]);a=self.assess();c=self.ttp(ttp_assessment_id=a)
            self.review(c);self.execute('protection',c)
            v=self.s.get(self.lot);self.assertAlmostEqual(v['protection'],line);self.assertEqual(v['R0'],10)
            self.assertFalse(v['current_ttp_assessment']['data']['algorithm_detected_absence'])
    def test_suitable_or_unknown_cannot_enable(self):
        self.obs(high=160)
        for state,points in [('suitable',[{'bar_id':2,'state':'suitable','reason':'人工认为该点可作移动点'}]),('unknown',[])]:
            a=self.assess(state=state,considered_points=points);c=self.ttp(ttp_assessment_id=a)
            with self.assertRaises(ValueError):self.review(c)
    def test_new_observation_cannot_reuse_old_assessment(self):
        self.obs(high=160);a=self.assess();c=self.ttp(ttp_assessment_id=a);self.review(c)
        self.obs(high=170,cutoff='2026-10-04T07:00:00Z',quote_time='2026-10-04T07:00:00Z')
        with self.assertRaises(ValueError):self.review(c)
        with self.assertRaises(ValueError):self.execute('protection',c)
        c2=self.ttp(ttp_assessment_id=a)
        with self.assertRaises(ValueError):self.review(c2)
    def test_replacement_assessment_blocks_old_candidate_preserves_protection(self):
        self.obs(high=160);a=self.assess();c=self.ttp(ttp_assessment_id=a);self.review(c);self.execute('protection',c)
        before=self.s.export();self.assess(state='unknown')
        with self.assertRaises(ValueError):self.review(c)
        with self.assertRaises(ValueError):self.execute('fill',c,price=138.4,quantity=10)
        v=self.s.get(self.lot);self.assertEqual(v['protection'],138.4);self.assertEqual(v['R0'],10)
        self.assertEqual(self.s.export()['data']['events'][:len(before['data']['events'])],before['data']['events'])
    def test_binding_scope_and_points_required(self):
        self.obs(high=160)
        for change in ({'input_sha256':'wrong'},{'cutoff':'2026-10-04T05:00:00Z'},
                       {'scope_bar_ids':[2]},{'scope_reason':''},
                       {'considered_points':[{'bar_id':2,'state':'unknown','reason':'不确定'}]}):
            with self.assertRaises(ValueError):self.assess(**change)
    def test_threshold_equal_and_swing_stay_pending(self):
        for style,high in [('trend',150),('swing5',130),('swing5',140)]:
            self.lot=self.make(style=style);self.obs(high=high);a=self.assess();c=self.ttp(ttp_assessment_id=a)
            with self.assertRaises(ValueError):self.review(c)
    def test_frozen_FX_directional_source_above_three_works_equal_pending(self):
        for direction,choice,peak in [('long','fx_swing3_ht2_long',140),('short','fx_swing3_ht2_short',60)]:
            self.lot=self.make(market='fx',style='swing5',direction=direction,
                               initial_stop=90 if direction=='long' else 110,ttp_branch_choice=choice)
            b={'id':0,'time':'2026-10-04T01:00:00Z','open':100,'high':max(100,peak),'low':min(100,peak),'close':peak}
            self.obs(bars=[b]);a=self.assess();c=self.ttp(ttp_assessment_id=a);self.review(c)
            v=self.s.get(self.lot);self.assertEqual(v['latest_observation']['data']['management_gate'],3)
            self.assertFalse(v['ttp_branch']['teacher_audio_verified'])
        self.lot=self.make(market='fx',style='swing5',ttp_branch_choice='fx_swing3_ht2_long')
        self.obs(high=130);a=self.assess();c=self.ttp(ttp_assessment_id=a)
        with self.assertRaises(ValueError):self.review(c)
    def test_FX_missing_source_or_wrong_scope_cannot_bypass(self):
        self.lot=self.make(market='fx',style='swing5');self.obs(high=140);a=self.assess();c=self.ttp(ttp_assessment_id=a)
        with self.assertRaises(ValueError):self.review(c)
        for kw in ({'market':'us','style':'swing5'}, {'market':'fx','style':'trend'},
                   {'market':'fx','style':'swing5','direction':'short','initial_stop':110}):
            with self.assertRaises(ValueError):self.make(ttp_branch_choice='fx_swing3_ht2_long',**kw)
