"""Twelve plan acceptance boundaries, isolated evidence/holdings/plan databases."""
import sys,json,base64,tempfile,unittest,os,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services.plan_research import Store,digest,entry_issues,risk_reference
from web.services.holding_research import Store as Holdings,Conflict
from web.routes.plan_research import capture
from core.decision import decision_for_result
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jfl8AAAAASUVORK5CYII=')

class PlanTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp();self.n=0;config.CHARTS_DIR.mkdir();self.png=config.CHARTS_DIR/'fixture.png';self.png.write_bytes(PNG)
        self.dataset={'schema_version':1,'symbol':'TEST','market':'us','period':'1h','cutoff':'2026-10-02 10:30:00','bars':[{'id':i,'time':f'2026-10-01 {10+i:02d}:30:00' if i<5 else '2026-10-02 10:30:00','Open':100,'High':115,'Low':95,'Close':110,'Volume':100} for i in range(6)]}
        self.card={'analysis_direction':'long','total_klines':6,'ty_result':{'passed':True,'pending':False,'squeeze_start_idx':1,'squeeze_end_idx':4,'squeeze_length':4},'dn_result':{'pending':False,'direction':'bullish','trigger_idx':5,'merged_count':1},'input_evidence':{'dataset':self.dataset,'sha256':digest(self.dataset)}}
        self.grades={k:'S' for k in ('dl_grade','pt_grade','lk_grade','ty_grade','dn_grade')};self.grades['sf_grade']='1st';self.update_source()
        self.h=Holdings(Path(self.tmp.name)/'hold.db');self.s=Store(Path(self.tmp.name)/'plan.db',capture,self.h.get)
        with get_db() as c:c.execute("INSERT INTO labels(id,stock_id,dl_grade,reason,created_at,updated_at) VALUES('GT','s','C','保留原GT','2026-10-03','2026-10-03')")
    def update_source(self):
        with get_db() as c:c.execute('UPDATE stocks SET score_card_json=?,chart_path=?,kline_end_time=?,position_size=?,monitoring_state=?,dl_grade=?,pt_grade=?,lk_grade=?,sf_grade=?,ty_grade=?,dn_grade=? WHERE id=?',(json.dumps(self.card),str(self.png),'2026-10-02 10:30:00','1R','enabled',*[self.grades[k] for k in ('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade')],'s'))
    def draft(self,**kw):
        return {'source_kind':'instrument','source_record_id':'s','intent':'两个支点，先关注第三次测试','direction':'long','style':'trend','mode':'standard','reviewer':'tester','source':'合成工程','conditions':[],'risk':{},'checks':{},'personal_window':{'state':'unspecified'},**kw}
    def test_bound_analysis_identity_survives_create_and_revision(self):
        self.card['analysis_direction']='short'
        self.card['analysis_metadata']={'mode':'standard','direction':'short','task_id':'source-short'}
        self.update_source()
        self.create(direction='long',mode='intent')
        first=self.s.get(self.pid)
        self.assertEqual(first['revision']['data']['direction'],'short')
        self.assertEqual(first['revision']['data']['mode'],'standard')
        self.assertEqual(first['origin']['analysis_ref'],'source-short')
        self.s.command('bound-revision','revision',self.draft(direction='long',mode='intent')|{'plan_id':self.pid,'expected_version':first['version']})
        revised=self.s.get(self.pid)
        self.assertEqual(revised['revision']['data']['direction'],'short')
        self.assertEqual(revised['revision']['data']['mode'],'standard')
    def condition(self,**kw):return {'id':'one','purpose':'watch','level':110,'relation':'gte','basis':'closed_bar','period':'1h','clock':'historical_replay','rearm':'once_per_version','valid_from':'2026-10-02T13:30:00Z','valid_until':'2026-10-02T20:00:00Z','note':'研究预警，非入场',**kw}
    def create(self,**kw):
        self.n+=1;self.pid=self.s.command(str(self.n),'create',self.draft(**kw),origin=capture('instrument','s'))['plan_id'];return self.pid
    def cmd(self,kind,**data):
        self.n+=1;return self.s.command(str(self.n),kind,{'plan_id':self.pid,'expected_version':self.s.get(self.pid)['version'],**data})
    def review(self,qualification='watch_only'):return self.cmd('review',qualification=qualification,reviewer='tester',source='人工研究',note='核验阶段，不是老师GT')
    def activate(self):self.review();self.cmd('state',state='watching',reviewer='tester',source='测试',note='开启关注')
    def quote(self,**kw):return self.cmd('quote',**{'price':115,'time':'2026-10-02T14:30:00Z','status':'verified','bar_closed':True,'period':'1h','source':'手工合成行情',**kw})
    def ready_fields(self):return {'risk':{'entry':100,'initial_stop':90,'budget':1000,'price_currency':'USD','budget_currency':'USD','quantity_step':1,'multiplier':1,'quantity_unit':'shares','source':'个人显式预算','costs':{'state':'confirmed','scope':'entry_and_stop_exit','currency':'USD','fixed_amount':0,'per_quantity_amount':0,'slippage_price_distance':0,'source':'明确零成本合成工程样本；不是券商费率','as_of':'2026-10-02T14:00:00Z'}},'checks':{'fundamental':'approved','earnings':'reviewed','rule_evidence':'approved','note':'资料及未知风险逐项人工声明'},'personal_window':{'state':'configured','timezone':'America/New_York','start':'09:30','end':'16:00'}}
    def test_P01_light_draft_source_and_GT_frozen(self):
        self.create();v=self.s.get(self.pid);self.assertEqual(v['state'],'draft');self.assertIsNone(v['risk_reference']['quantity'])
        before=v['origin']['input_sha256'];self.dataset['bars'][0]['Close']=109;self.card['input_evidence']['sha256']=digest(self.dataset);self.update_source();self.png.write_bytes(PNG+b'changed')
        self.assertEqual(self.s.get(self.pid)['origin']['input_sha256'],before);self.assertEqual(base64.b64decode(self.s.get(self.pid)['origin']['chart_base64']),PNG)
        with get_db() as c:self.assertEqual(c.execute("SELECT reason FROM labels WHERE id='GT'").fetchone()[0],'保留原GT')
    def test_P02_two_points_watch_not_entry(self):
        self.grades['pt_grade']='C';self.update_source();self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick();v=self.s.get(self.pid)
        self.assertEqual(v['qualification'],'watch_only');self.assertEqual(len(v['deliveries']),1);self.assertFalse(v['deliveries'][0]['data']['external_order_sent'])
        with self.assertRaises(ValueError):self.review('entry_ready')
    def test_P03_incomplete_ready_rejected_but_draft_saved(self):
        self.create();self.assertTrue(self.s.get(self.pid)['entry_issues'])
        with self.assertRaises(ValueError):self.review('entry_ready')
    def test_P04_C_SF2_and_SF3_reset_cannot_bypass(self):
        for sf,c in [('1st','C'),('2nd','S'),('3rd','S')]:
            self.grades['sf_grade']=sf;self.grades['lk_grade']=c;self.update_source();self.create(**self.ready_fields())
            with self.assertRaises(ValueError):self.review('entry_ready')
        self.grades['sf_grade']='1st';self.grades['lk_grade']='S';self.card['release_phase_evidence']={'reset_required':True};self.update_source();self.create(**self.ready_fields())
        with self.assertRaises(ValueError):self.review('entry_ready')
    def test_P05_revision_pauses_old_delivery_and_reviewer_revocation(self):
        self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick(fail_sink=True);old=self.s.get(self.pid);rid=old['revision']['id'];oid=old['deliveries'][0]['id']
        self.cmd('revision',**self.draft(intent='新版等待完整证据',conditions=[self.condition()]));v=self.s.get(self.pid);self.assertEqual(v['state'],'draft');self.assertEqual(v['deliveries'][0]['state'],'cancelled');self.s.tick();self.assertNotEqual(v['revision']['id'],rid)
        self.assertEqual(v['deliveries'][0]['data']['revision_id'],rid)
        self.activate();self.quote();self.s.tick();self.review('pending');self.s.tick();self.assertEqual(self.s.get(self.pid)['state'],'needs_review')
    def test_P06_FX_units_and_frozen_R_reference(self):
        d=self.draft(**self.ready_fields());self.assertEqual(risk_reference(d)['quantity'],100)
        d['risk']['price_currency']='HKD';self.assertIsNone(risk_reference(d)['quantity']);d['risk'].update(fx=.13,fx_source='手工研究汇率',fx_time='2026-10-02T14:00:00Z');self.assertEqual(risk_reference(d)['quantity'],769)
        del d['risk']['multiplier'];self.assertIsNone(risk_reference(d)['quantity'])
    def test_P07_unclosed_closed_market_stale_and_preanchor(self):
        for cond,quote,expected in [({}, {'time':'2026-10-02T14:00:00Z'},0),({}, {'bar_closed':False},0),({}, {'status':'stale'},0),({}, {'time':'2026-10-03T14:30:00Z'},0),({'basis':'preanchored_exception','anchor_time':'2026-10-02T14:00:00Z','anchor_source':'提前冻结例外依据'}, {'bar_closed':False},0)]:
            self.create(conditions=[self.condition(**cond)]);self.activate();self.quote(**quote);self.s.tick();self.assertEqual(len(self.s.get(self.pid)['deliveries']),expected)
        with self.assertRaises(ValueError):self.create(conditions=[self.condition(basis='preanchored_exception')])
    def test_P08_local_failure_retry_repeat_and_restart(self):
        self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick(fail_sink=True);oid=self.s.get(self.pid)['deliveries'][0]['id'];self.assertEqual(self.s.get(self.pid)['deliveries'][0]['state'],'failed')
        self.s.tick();self.s.tick();other=Store(self.s.path,capture,self.h.get);other.tick();snapshot=other.export();self.assertEqual(len(snapshot['data']['sink']),1);self.assertEqual(snapshot['data']['sink'][0]['id'],oid)
        self.cmd('read',delivery_id=oid,state='ignored',note='人工忽略');self.assertEqual(self.s.get(self.pid)['deliveries'][0]['state'],'sent_sink')
    def test_P09_one_R_alert_does_not_change_actual_research_protection_or_window(self):
        lid=self.h.command('lot','lot',{'symbol':'TEST','market':'us','direction':'long','style':'trend','currency':'USD','contract':'TEST','entry':100,'initial_stop':90,'quantity':10,'entry_time':'2026-10-02T13:30:00Z','source':'人工研究填报非账户','breakeven_policy':'user_1R'})['lot_id'];l=self.h.get(lid);frozen={k:l[k] for k in ('id','symbol','market','direction','entry','initial_stop','R0','quantity','currency','style','rule_version','breakeven_policy')}
        d=self.draft(conditions=[self.condition(purpose='holding_1R',level=999)],personal_window={'state':'configured','timezone':'America/New_York','start':'01:00','end':'02:00'})
        self.pid=self.s.command('create-held','create',d,origin=capture('instrument','s'),lot=frozen)['plan_id'];self.activate();self.quote();self.s.tick();v=self.s.get(self.pid);self.assertEqual(v['deliveries'][0]['data']['effective_level'],110);self.assertEqual(self.h.get(lid)['protection'],90);self.assertEqual(self.h.get(lid)['R0'],10)
        self.assertIn('未改变',v['deliveries'][0]['data']['message'])
    def test_short_reference_and_one_R_reminder(self):
        d=self.draft(direction='short',**self.ready_fields());d['risk']['initial_stop']=110
        self.assertEqual(risk_reference(d)['quantity'],100)
        lid=self.h.command('short-lot','lot',{'symbol':'TEST','market':'us','direction':'short','style':'trend','currency':'USD','contract':'TEST','entry':100,'initial_stop':110,'quantity':10,'entry_time':'2026-10-02T13:30:00Z','source':'合成工程非账户','breakeven_policy':'user_1R'})['lot_id'];l=self.h.get(lid)
        frozen={k:l[k] for k in ('id','symbol','market','direction','entry','initial_stop','R0','quantity','currency','style','rule_version','breakeven_policy')}
        d=self.draft(direction='short',conditions=[self.condition(purpose='holding_1R',level=999)])
        self.pid=self.s.command('create-short','create',d,origin=capture('instrument','s'),lot=frozen)['plan_id'];self.activate();self.quote(price=85);self.s.tick()
        self.assertEqual(self.s.get(self.pid)['deliveries'][0]['data']['effective_level'],90)
        self.assertEqual(self.h.get(lid)['protection'],110);self.assertEqual(self.h.get(lid)['R0'],10)
    def test_P10_no_auto_exit_or_paper_orders(self):
        self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick()
        with get_db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM paper_orders').fetchone()[0],0)
        self.assertTrue(all(e['kind'] not in ('fill','protection') for e in self.s.get(self.pid)['events']))
    def test_P11_closed_and_ignored_different_delivery_state(self):
        self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick(fail_sink=True);self.cmd('state',state='closed',reason='cancelled',reviewer='tester',source='测试',note='取消');self.s.tick();self.assertEqual(self.s.get(self.pid)['deliveries'][0]['state'],'cancelled')
        with self.assertRaises(ValueError):self.cmd('state',state='watching',reviewer='tester',source='测试',note='不能复活')
        with self.assertRaises(ValueError):self.review('watch_only')
        with self.assertRaises(ValueError):self.quote()
        with self.assertRaises(ValueError):self.cmd('revision',**self.draft())
        self.create(conditions=[self.condition()]);self.activate();self.quote(time='2026-10-03T14:30:00Z');self.s.tick();self.assertEqual(self.s.get(self.pid)['state'],'closed')
    def test_P12_API_export_empty_restore_and_default_disabled(self):
        from fastapi.testclient import TestClient
        from web.app import app
        client=TestClient(app)
        with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_ENABLED':'0'}):self.assertEqual(client.get('/research/plans').status_code,404)
        with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_ENABLED':'1','ZQ_PLAN_RESEARCH_DB':str(self.s.path),'ZQ_HOLDING_RESEARCH_ENABLED':'0'}):
            body=self.draft();res=client.post('/api/research/plans/command',json={'key':'API-create','kind':'create','data':body});self.assertEqual(res.status_code,200);pid=res.json()['plan_id'];self.assertEqual(client.get('/api/research/plans/'+pid+'/chart').content,PNG)
            exp=client.get('/api/research/plans/export');self.assertIn('attachment',exp.headers['content-disposition']);snapshot=exp.json()
        empty=Store(Path(self.tmp.name)/'restored.db');empty.restore(snapshot);self.assertEqual(empty.export(),snapshot);self.assertEqual([v['id'] for v in empty.get()],[v['id'] for v in Store(self.s.path).get()])
        with self.assertRaises(Conflict):empty.restore(snapshot)
        with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_ENABLED':'1','ZQ_PLAN_RESEARCH_DB':str(config.DB_PATH)}):self.assertEqual(client.get('/research/plans').status_code,503)
    def test_quote_future_idempotent_and_stale_version(self):
        self.create();self.n+=1;data={'plan_id':self.pid,'expected_version':self.s.get(self.pid)['version'],'price':115,'time':'2026-10-02T14:30:00Z','status':'verified','bar_closed':True,'period':'1h','source':'合成'}
        a=self.s.command('quote-same','quote',data);self.assertEqual(a,self.s.command('quote-same','quote',data))
        with self.assertRaises(Conflict):self.s.command('quote-same','quote',{**data,'price':116})
        with self.assertRaises(Conflict):self.s.command('stale','quote',data)
        with self.assertRaises(ValueError):self.quote(time='2099-10-02T14:30:00Z')
    def test_current_source_change_blocks_old_approved_plan(self):
        self.create(conditions=[self.condition()],**self.ready_fields());self.review('entry_ready');self.cmd('state',state='watching',reviewer='tester',source='合成',note='已准备');self.quote();self.grades['lk_grade']='C';self.update_source();self.s.tick();self.assertEqual(len(self.s.get(self.pid)['deliveries']),0)
    def test_personal_window_blocks_new_attention_not_protection(self):
        self.create(conditions=[self.condition()],personal_window={'state':'configured','timezone':'America/New_York','start':'01:00','end':'02:00'});self.activate();self.quote();self.s.tick();self.assertEqual(len(self.s.get(self.pid)['deliveries']),0)

if __name__=='__main__':unittest.main()
