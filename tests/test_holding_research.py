"""Holding research contract checks; writes only independent temporary ledgers."""
import json,math,tempfile,unittest,sys,os,hashlib,sqlite3
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from web.services.holding_research import Store,Conflict

class HoldingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'research.db');self.n=0
        self.lot=self.make()
    def tearDown(self):self.tmp.cleanup()
    def cmd(self,kind,data,key=None):
        self.n+=1
        if kind!='lot':data={'lot_id':self.lot,'expected_version':self.s.get(self.lot)['version'],**data}
        return self.s.command(key or str(self.n),kind,data)
    def make(self,**kw):
        return self.cmd('lot',{'symbol':'TEST','market':'us','direction':'long','style':'trend','currency':'USD','contract':'TEST','entry':100,'initial_stop':90,'quantity':10,'entry_time':'2026-10-04T00:00:00Z','source':'隔离工程案例',**kw})['lot_id']
    def obs(self,high=108,low=103,**kw):
        bars=[{'id':i,'time':f'2026-10-04T0{i}:00:00Z','open':105,'high':max(high,106),'low':103 if i==2 else 104,'close':105} for i in range(6)]
        bars[-1].update(high=high,close=min(high,107.5))
        selected=kw.get('bars',bars);cutoff=kw.get('cutoff','2026-10-04T06:00:00Z')
        # Explicit synthetic bucket semantics; these fixtures make no provider claim.
        for i,b in enumerate(selected):
            if 'bar_start' in b:continue
            start=self.s.get(self.lot)['entry_time'] if len(selected)==1 else b['time']
            end=selected[i+1]['time'] if i+1<len(selected) else cutoff
            b.update(bar_start=start,bar_end=end,time_label='start',closed=True,time=start)
        return self.cmd('observation',{'cutoff':'2026-10-04T06:00:00Z','source':'合成行情','bars':bars,'quote_status':'verified','quote_time':'2026-10-04T06:00:00Z',**kw})['event_id']
    def cand(self,obs=None,**kw):
        obs=obs or self.obs()
        return self.cmd('candidate',{'observation_id':obs,'type':'pivot','price':103,'bar_ids':[0,1,2,3,4],'breakout_bar':5,'breakout_level':107,'breakout_basis':'wick','conditions':dict.fromkeys(['geometry','advantages','flow','activation_context'],True),'note':'合成诊断，非老师GT',**kw})['event_id']
    def review(self,cand,state='verified'):
        return self.cmd('review',{'candidate_id':cand,'state':state,'reviewer':'tester','source':'合成测试','note':'仅工程验收'})
    def execute(self,kind,cand,**kw):
        return self.cmd(kind,{'candidate_id':cand,'execution_time':'2026-10-04T06:00:00Z','reviewer':'tester','source':'人工研究确认','note':'不发送订单',**kw})
    def test_T01_R_is_frozen_per_lot(self):
        other=self.make(entry=120,initial_stop=115);c=self.cand();self.review(c);self.execute('protection',c)
        self.assertEqual(self.s.get(self.lot)['R0'],10);self.assertEqual(self.s.get(other)['R0'],5)
    def test_T02_move_before_1R_and_no_retreat(self):
        c=self.cand();self.review(c);self.execute('protection',c);v=self.s.get(self.lot)
        self.assertLess(v['latest_observation']['data']['peak_r'],1);self.assertEqual(v['protection'],103)
        bad=self.cand(obs=v['latest_observation']['id'],price=99);self.assertTrue(self.s.get(self.lot)['events'][-1]['data']['issues'])
        with self.assertRaises(ValueError):self.review(bad)
        bars=[{'id':i,'time':f'2026-10-04T{i:02}:00:00Z','open':105,'high':109 if i==11 else 106,'low':101 if i==8 else 104,'close':108.5 if i==11 else 105} for i in range(6,12)]
        o=self.obs(bars=bars,cutoff='2026-10-04T12:00:00Z',quote_time='2026-10-04T12:00:00Z')
        c=self.cand(obs=o,price=101,bar_ids=[6,7,8,9,10],breakout_bar=11,breakout_level=108)
        self.review(c)
        with self.assertRaisesRegex(ValueError,'不能倒退'):self.execute('protection',c,execution_time='2026-10-04T12:00:00Z')
    def test_T03_future_candles_and_breakout(self):
        o=self.obs();c=self.cand(obs=o,bar_ids=[2,3,4,5,6]);self.assertTrue(self.s.get(self.lot)['events'][-1]['data']['issues'])
        with self.assertRaises(ValueError):self.review(c)
        c=self.cand(obs=o,breakout_bar=4)
        with self.assertRaises(ValueError):self.review(c)
    def test_T04_style_explicit(self):
        self.obs(high=141);v=self.s.get(self.lot)['latest_observation']['data'];self.assertEqual(v['gate_state'],'below');self.assertIsNone(v['fixed_target'])
        self.lot=self.make(style='swing5');self.obs(high=141);v=self.s.get(self.lot)['latest_observation']['data'];self.assertEqual(v['gate_state'],'not_applicable');self.assertIsNone(v['management_gate']);self.assertEqual(v['fixed_target'],150)
        with self.assertRaises(ValueError):self.make(style='automatic')
    def test_T05_exact_3R_5R_pending(self):
        for style,high in [('trend',150),('swing5',130)]:
            self.lot=self.make(style=style,**({'market':'fx','ttp_branch_choice':'fx_swing3_ht2_long'} if style=='swing5' else {}));o=self.obs(high=high);v=self.s.get(self.lot)['latest_observation']['data'];self.assertEqual(v['gate_state'],'unresolved_equal')
            c=self.cand(obs=o,type='ttp',price=v['ttp_reference'])
            with self.assertRaises(ValueError):self.review(c)
    def test_T06_36percent_long_short(self):
        for entry,stop,peak,direction,line in [(539,530,690,'long',635.64),(2280,2270,2634,'long',2506.56),(690,700,539,'short',593.36)]:
            self.lot=self.make(entry=entry,initial_stop=stop,direction=direction);bar={'id':0,'time':'2026-10-04T01:00:00Z','open':entry,'high':max(entry,peak),'low':min(entry,peak),'close':peak}
            self.obs(bars=[bar]);self.assertAlmostEqual(self.s.get(self.lot)['latest_observation']['data']['ttp_reference'],line)
    def test_T07_peak_uses_held_period_and_updates(self):
        self.obs(high=141);a=self.s.get(self.lot)['latest_observation']['data'];self.assertEqual(a['peak_r'],4.1)
        self.obs(bars=[{'id':6,'time':'2026-10-04T06:00:00Z','bar_start':'2026-10-04T06:00:00Z','bar_end':'2026-10-04T07:00:00Z','time_label':'start','closed':True,'open':130,'high':135,'low':120,'close':125}],cutoff='2026-10-04T07:00:00Z');b=self.s.get(self.lot)['latest_observation']['data'];self.assertEqual(b['peak'],141);self.assertIsNone(b['automatic_action'])
    def test_T08_unknown_active_exit_no_execution(self):
        c=self.cand(type='active_exit',conditions={'geometry':True});
        with self.assertRaises(ValueError):self.review(c)
        with self.assertRaises(ValueError):self.execute('fill',c,quantity=5,price=105)
    def test_T09_disputed_protection_not_relaxed(self):
        c=self.cand();self.review(c);e=self.execute('protection',c)['event_id'];self.cmd('correction',{'target_id':e,'reviewer':'tester','source':'纠正','note':'保护有争议'})
        v=self.s.get(self.lot);self.assertEqual(v['protection'],103);self.assertTrue(v['protection_disputed']);self.assertEqual(v['R0'],10)
    def test_T10_lots_same_symbol_independent(self):
        other=self.make(entry=120,initial_stop=115,quantity=7);c=self.cand();self.review(c);self.execute('fill',c,quantity=5,price=108)
        self.assertEqual(self.s.get(self.lot)['remaining'],5);self.assertEqual(self.s.get(other)['remaining'],7)
    def test_T11_partial_fill_idempotent_and_correction(self):
        c=self.cand();self.review(c);data={'candidate_id':c,'execution_time':'2026-10-04T06:00:00Z','reviewer':'tester','source':'manual','note':'半笔','quantity':5,'price':108,'lot_id':self.lot,'expected_version':self.s.get(self.lot)['version']}
        first=self.s.command('same','fill',data);self.assertEqual(first,self.s.command('same','fill',data));self.assertEqual(self.s.get(self.lot)['remaining'],5)
        with self.assertRaises(Conflict):self.s.command('same','fill',{**data,'quantity':4})
        with self.assertRaises(Conflict):self.execute('fill',c,quantity=5,price=108)
        self.cmd('correction',{'target_id':first['event_id'],'reviewer':'tester','source':'更正','note':'仅更正研究记录'});self.assertEqual(self.s.get(self.lot)['remaining'],10)
        self.assertFalse(self.s.get(self.lot)['events'][-1]['data']['external_order_cancelled'])
    def test_T12_OHLC_not_inferred_fill(self):
        self.obs(high=160);v=self.s.get(self.lot);self.assertEqual(v['remaining'],10);self.assertEqual(v['protection'],90)
        self.assertEqual([e['kind'] for e in v['events']],['observation'])
    def test_T13_stale_quote_and_cutoff(self):
        o=self.obs(quote_status='stale');c=self.cand(obs=o)
        with self.assertRaises(ValueError):self.review(c)
        with self.assertRaises(ValueError):self.obs(cutoff='2026-10-04T04:00:00Z')
        with self.assertRaises(ValueError):self.obs(cutoff='2026-10-04T08:00:00')
    def test_T14_continuous_contract_rejected(self):
        with self.assertRaises(ValueError):self.make(market='futures',contract='UR9999')
        lid=self.make(market='futures',contract='UR2305');self.assertEqual(self.s.get(lid)['contract'],'UR2305')
    def test_T15_audit_backup_restore_and_revoked_review(self):
        c=self.cand();self.review(c);self.review(c,'revoked')
        with self.assertRaises(ValueError):self.execute('protection',c)
        snapshot=self.s.export();restored=Store(Path(self.tmp.name)/'restored.db');restored.restore(snapshot);self.assertEqual(restored.export(),snapshot)
        with self.assertRaises(Conflict):restored.restore(snapshot)
        conn=self.s.connect()
        with self.assertRaises(sqlite3.IntegrityError):conn.execute('UPDATE lots SET data=\'{}\'')
        conn.close()
    def test_T16_API_flow_and_default_hidden(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        with patch.dict(os.environ,{'ZQ_HOLDING_RESEARCH_ENABLED':'0'}):self.assertEqual(client.get('/research/holdings').status_code,404)
        with patch.dict(os.environ,{'ZQ_HOLDING_RESEARCH_ENABLED':'1','ZQ_HOLDING_RESEARCH_DB':str(self.s.path)}):
            self.assertEqual(client.get('/research/holdings').status_code,200);self.assertEqual(client.get('/api/research/holdings/'+self.lot).json()['R0'],10)
            o=self.obs();c=self.cand(obs=o);self.review(c)
            data={'lot_id':self.lot,'expected_version':self.s.get(self.lot)['version'],'candidate_id':c,'execution_time':'2026-10-04T06:00:00Z','reviewer':'api','source':'隔离','note':'确认','quantity':5,'price':108}
            r=client.post('/api/research/holdings/command',json={'key':'api','kind':'fill','data':data});self.assertEqual(r.status_code,200);self.assertEqual(client.get('/api/research/holdings/'+self.lot).json()['remaining'],5)
            self.assertEqual(client.post('/api/research/holdings/command',json={'key':'api','kind':'fill','data':data}).json(),r.json())
            invalid={'lot_id':self.lot,'expected_version':self.s.get(self.lot)['version'],'observation_id':o,'type':'pivot','price':103,'bar_ids':[0,1,2,3,4],'breakout_bar':5,'breakout_level':107,'breakout_basis':'wick','conditions':'invalid','note':'bad payload'}
            self.assertEqual(client.post('/api/research/holdings/command',json={'key':'invalid','kind':'candidate','data':invalid}).status_code,422)
            self.assertEqual(client.post('/api/research/holdings/command',json={'key':'invalid-version','kind':'candidate','data':{**invalid,'expected_version':True}}).status_code,422)
            self.assertEqual(client.get('/api/research/holdings/export').status_code,200)
    def test_invalid_quantity_future_execution_and_new_observation(self):
        for value in [float('nan'),float('inf'),0,-1,True]:
            with self.assertRaises(ValueError):self.make(entry=value)
        c=self.cand();self.review(c)
        with self.assertRaises(ValueError):self.execute('fill',c,price=108,quantity=11)
        with self.assertRaises(ValueError):self.execute('protection',c,execution_time='2026-10-04T03:00:00Z')
        self.obs(cutoff='2026-10-04T07:00:00Z')
        with self.assertRaises(Conflict):self.execute('protection',c)
    def test_production_path_rejected_and_optimistic_conflict(self):
        from fastapi.testclient import TestClient
        from web.app import app
        from web import config
        client=TestClient(app)
        with patch.dict(os.environ,{'ZQ_HOLDING_RESEARCH_ENABLED':'1','ZQ_HOLDING_RESEARCH_DB':str(config.DB_PATH)}):
            self.assertEqual(client.get('/api/research/holdings').status_code,503)
        with self.assertRaises(Conflict):self.s.command('stale','observation',{'lot_id':self.lot,'expected_version':999})
    def test_quote_time_unknown_and_low_R_TTP_not_pivot_gate(self):
        o=self.obs(quote_time=None);c=self.cand(obs=o)
        with self.assertRaises(ValueError):self.review(c)
        self.lot=self.make();o=self.obs();v=self.s.get(self.lot)['latest_observation']['data']
        c=self.cand(obs=o,type='ttp',price=v['ttp_reference'])
        with self.assertRaises(ValueError):self.review(c)
    def test_breakeven_user_choice_frozen_not_universal(self):
        self.lot=self.make(breakeven_policy='unspecified');o=self.obs(high=115);c=self.cand(obs=o,type='breakeven',price=100)
        with self.assertRaises(ValueError):self.review(c)
        self.lot=self.make(breakeven_policy='user_1R');o=self.obs(high=115);c=self.cand(obs=o,type='breakeven',price=100);self.review(c)
        self.assertEqual(self.s.get(self.lot)['protection'],90)

class ActiveExitTests(unittest.TestCase):
    setUp=HoldingTests.setUp
    tearDown=HoldingTests.tearDown
    cmd=HoldingTests.cmd
    make=HoldingTests.make
    obs=HoldingTests.obs
    cand=HoldingTests.cand
    review=HoldingTests.review
    execute=HoldingTests.execute

    def policy(self,**kw):
        return self.cmd('exit_policy',{'half_basis':'remaining','rounding':'exact','quantity_step':1,'repeat_policy':'once','acknowledge_unresolved':True,'reviewer':'tester','source':'研究者显式选择','note':'来源未决',**kw})['event_id']
    def active(self,**kw):
        o=self.s.get(self.lot)['latest_observation']
        if not o:self.obs(high=149);o=self.s.get(self.lot)['latest_observation']
        return self.cmd('active_exit_review',{'observation_id':o['id'],'input_sha256':o['data']['input_sha256'],'state':'verified','conditions':{n:{'state':'satisfied','note':'合成工程依据，非老师GT','bar_ids':[0,1]} for n in ('prior_environment','profitable','adverse_price','feedback','activation_context')},'volume':{'state':'not_required','note':'显式人工价格资格，不以量单项触发','bar_ids':[]},'reviewer':'tester','source':'ASR研究索引','note':'只验工程',**kw})['event_id']
    def suggest(self,r=None,p=None):
        p=p or self.policy();r=r or self.active()
        eid=self.cmd('exit_suggestion',{'review_id':r,'policy_id':p,'reviewer':'tester','source':'人工研究','note':'尚未成交'})['event_id']
        return next(e for e in self.s.get(self.lot)['exit_suggestions'] if e['id']==eid)
    def fill(self,s,**kw):
        return self.cmd('fill',{'suggestion_id':s['id'],'execution_time':s['data']['confirm_cutoff'],'price':107,'quantity':s['data']['quantity'],'reviewer':'tester','source':'手工成交填报','note':'不发送订单',**kw})
    def update(self,r,state='revoked'):
        return self.cmd('active_exit_review',{'review_id':r,'state':state,'reviewer':'tester','source':'更正复核','note':'重新判断'})

    def test_T08_peak_not_current_and_long_short(self):
        for direction,entry,stop,high,low,close in [('long',100,90,160,100,130),('short',200,210,200,140,170)]:
            self.lot=self.make(direction=direction,entry=entry,initial_stop=stop)
            b={'id':0,'time':'2026-10-04T01:00:00Z','open':entry,'high':high,'low':low,'close':close}
            self.obs(bars=[b]);p=self.policy();conditions={n:{'state':'satisfied','note':'镜像案例','bar_ids':[0]} for n in ('prior_environment','profitable','adverse_price','feedback','activation_context')}
            r=self.active(conditions=conditions);s=self.suggest(r,p)
            self.assertEqual(s['data']['peak_r'],6);self.assertEqual(s['data']['current_r'],3)
            self.assertEqual(s['data']['action'],'full');self.assertEqual(s['data']['quantity'],10);self.assertTrue(s['available'])
            self.assertEqual(self.s.get(self.lot)['remaining'],10);self.fill(s);self.assertEqual(self.s.get(self.lot)['remaining'],0)
    def test_T08_49_50_51_and_swing_source_scope(self):
        for style,peak,action in [('trend',149,'half'),('trend',150,None),('trend',151,'full'),('swing5',160,None)]:
            self.lot=self.make(style=style);self.obs(high=peak);s=self.suggest()
            self.assertEqual(s['data']['action'],action)
            self.assertEqual(s['available'],action is not None)
            if action is None:
                with self.assertRaises(Conflict):self.fill(s,quantity=1)
            self.assertEqual(self.s.get(self.lot)['latest_observation']['data']['management_gate'],None if style=='swing5' else 5)
    def test_T08_volume_only_environment_unknown_and_no_profit(self):
        self.obs(high=149)
        good={n:{'state':'satisfied','note':'合成依据','bar_ids':[0]} for n in ('prior_environment','profitable','adverse_price','feedback','activation_context')}
        for key in ('prior_environment','adverse_price','feedback','activation_context'):
            bad={**good,key:{'state':'unknown','note':'未知','bar_ids':[]}}
            with self.assertRaises(ValueError):self.active(conditions=bad,volume={'state':'supporting','note':'大量','bar_ids':[0]})
        self.lot=self.make();self.obs(bars=[{'id':0,'time':'2026-10-04T01:00:00Z','open':100,'high':160,'low':95,'close':98}])
        one={n:{'state':'satisfied','note':'手工声称','bar_ids':[0]} for n in good}
        with self.assertRaisesRegex(ValueError,'盈利'):self.active(conditions=one)
    def test_T08_visible_bars_hash_and_quote_guard(self):
        self.obs(high=149)
        good={n:{'state':'satisfied','note':'依据','bar_ids':[0]} for n in ('prior_environment','profitable','adverse_price','feedback','activation_context')}
        with self.assertRaises(ValueError):self.active(conditions={**good,'feedback':{'state':'satisfied','note':'未来','bar_ids':[9]}})
        with self.assertRaises(Conflict):self.active(input_sha256='forged')
        self.lot=self.make();self.obs(high=149,quote_status='stale')
        with self.assertRaises(ValueError):self.active()
    def test_T08_explicit_quantity_policy_and_rounding(self):
        with self.assertRaises(ValueError):self.policy(half_basis=None)
        with self.assertRaises(ValueError):self.policy(acknowledge_unresolved=False)
        for rounding,qty,ready in [('exact',None,False),('floor',2,True),('ceil',3,True)]:
            self.lot=self.make(quantity=5);self.obs(high=149);p=self.policy(rounding=rounding);s=self.suggest(p=p)
            self.assertEqual(s['data']['quantity'],qty);self.assertEqual(s['available'],ready)
        self.lot=self.make(quantity=1);self.obs(high=149);s=self.suggest(p=self.policy(rounding='ceil'));self.assertFalse(s['available'])
    def test_T08_new_observation_revocation_pending_supersession(self):
        for mode in ('observation','revoked','pending','rejected','new_review','policy'):
            self.lot=self.make();self.obs(high=149);s=self.suggest()
            if mode=='observation':self.obs(high=149,cutoff='2026-10-04T07:00:00Z',quote_time='2026-10-04T07:00:00Z')
            elif mode=='new_review':self.active(state='pending')
            elif mode=='policy':self.policy(rounding='floor')
            else:self.update(s['data']['review_id'],mode)
            with self.assertRaises(Conflict):self.fill(s)
            self.assertEqual(self.s.get(self.lot)['remaining'],10)
    def test_T08_repeated_half_once_vs_per_review(self):
        for policy,expected in [('once',False),('per_review',True)]:
            self.lot=self.make();self.obs(high=149);p=self.policy(repeat_policy=policy,quantity_step=.5);s=self.suggest(p=p);self.fill(s)
            r=self.active();s2=self.suggest(r,p);self.assertEqual(s2['available'],expected)
            self.assertEqual(s2['data']['quantity'],2.5)
    def test_T08_half_basis_and_independent_lots(self):
        self.lot=self.make();other=self.make(entry=120,initial_stop=115,quantity=7)
        self.obs(high=149);p=self.policy(repeat_policy='per_review',quantity_step=.5);s=self.suggest(p=p);self.fill(s)
        r=self.active();s2=self.suggest(r,p);self.assertEqual(s2['data']['quantity'],2.5);self.assertTrue(s2['available'])
        self.fill(s2);self.assertEqual(self.s.get(self.lot)['remaining'],2.5);self.assertEqual(self.s.get(other)['remaining'],7)
        p=self.policy(half_basis='original',quantity_step=.5,repeat_policy='per_review');s3=self.suggest(self.active(),p);self.assertFalse(s3['available'])
    def test_T08_fill_retry_version_variance_and_correction(self):
        s=self.suggest();v=self.s.get(self.lot)
        data={'lot_id':self.lot,'expected_version':v['version'],'suggestion_id':s['id'],'execution_time':s['data']['confirm_cutoff'],'price':107,'quantity':5,'reviewer':'tester','source':'actual','note':'actual'}
        a=self.s.command('fill-same','fill',data);self.assertEqual(self.s.command('fill-same','fill',data),a)
        with self.assertRaises(Conflict):self.s.command('fill-same','fill',{**data,'quantity':4})
        with self.assertRaises(Conflict):self.fill(s)
        self.cmd('correction',{'target_id':a['event_id'],'reviewer':'tester','source':'纠错','note':'未撤销真实成交'})
        self.assertEqual(self.s.get(self.lot)['remaining'],10)
        with self.assertRaises(ValueError):self.fill(s,quantity=4)
        self.fill(s,quantity=4,acknowledge_variance=True,variance_note='真实手工只成交四份')
        self.assertEqual(self.s.get(self.lot)['remaining'],6)
        self.assertFalse(self.s.get(self.lot)['events'][-1]['data']['external_order_sent'])
    def test_T08_different_suggestions_cannot_execute_same_review(self):
        p=self.policy();r=self.active();a=self.suggest(r,p);b=self.suggest(r,p);self.fill(a)
        with self.assertRaises(Conflict):self.fill(b)
    def test_T08_generic_active_exit_cannot_bypass_or_relax_protection(self):
        c=self.cand();self.review(c);self.execute('protection',c);self.assertEqual(self.s.get(self.lot)['protection'],103)
        c=self.cand(obs=self.s.get(self.lot)['latest_observation']['id'],type='active_exit')
        with self.assertRaises(ValueError):self.review(c)
        with self.assertRaises(ValueError):self.execute('fill',c,price=107,quantity=5)
        self.active(state='pending');self.assertEqual(self.s.get(self.lot)['protection'],103)
    def test_T08_future_confirmation_and_API_restore(self):
        s=self.suggest()
        with self.assertRaises(ValueError):self.fill(s,execution_time='2026-10-04T07:00:00Z')
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        with patch.dict(os.environ,{'ZQ_HOLDING_RESEARCH_ENABLED':'1','ZQ_HOLDING_RESEARCH_DB':str(self.s.path)}):
            payload={'lot_id':self.lot,'expected_version':self.s.get(self.lot)['version'],'review_id':s['data']['review_id'],'state':'revoked','reviewer':'api','source':'人工','note':'撤回'}
            res=client.post('/api/research/holdings/command',json={'kind':'active_exit_review','key':'api-revoke','data':payload});self.assertEqual(res.status_code,200)
            self.assertFalse(client.get('/api/research/holdings/'+self.lot).json()['exit_suggestions'][0]['available'])
            snapshot=client.get('/api/research/holdings/export').json()
        restored=Store(Path(self.tmp.name)/'restore-active.db');restored.restore(snapshot)
        self.assertEqual(restored.export(),snapshot);self.assertFalse(restored.get(self.lot)['exit_suggestions'][0]['available'])
        with self.assertRaises(Conflict):restored.restore(snapshot)

if __name__=='__main__':unittest.main()
