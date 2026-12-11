"""Intent API: real frozen input, selected event chain, negative and unknown cases."""
import copy,json,hashlib,base64,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from web import config
from web.database import init_db,get_connection
from web.app import app
from web.services.intent_research import digest,migrate
from core.intent import policy

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nQAAAABJRU5ErkJggg==')

def dataset():
    bars=[]
    for i in range(36):
        # Tests separated by full bars away from the level; later breakout and retest.
        p=100 if i in (2,8,14,25) else 106
        bars.append(dict(id=i,time=f'2026-10-01 {i//6+9:02d}:{(i%6)*10:02d}:00',Open=p,High=p+1,Low=p-1,Close=p+.5,Volume=100))
    return dict(schema_version=1,symbol='INTENT',market='cn',period='1h',bar_time_convention='synthetic_engineering_timestamp',cutoff=bars[-1]['time'],bars=bars)

class IntentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.patch=patch.multiple(config,DB_PATH=root/'db.sqlite',CHARTS_DIR=root/'charts',LABELED_CASES_CSV=root/'labels.csv',IMPORT_LABELED_CASES=False,INTENT_RESEARCH_ENABLED=True)
        self.patch.start();config.CHARTS_DIR.mkdir();(config.CHARTS_DIR/'s.png').write_bytes(PNG);init_db()
        self.data=dataset();self.inputsha=digest(self.data)
        with get_connection() as c:
            for sid,end in [('s',None),('gt','2026-10-01')]:
                c.execute('INSERT INTO stocks(id,symbol,market,end_date,status,score_card_json,chart_path,created_at) VALUES (?,?,?,?,?,?,?,?)',(sid,'INTENT','cn',end,'completed',json.dumps({'input_evidence':{'dataset':self.data,'sha256':self.inputsha}}),str(config.CHARTS_DIR/'s.png'),'old'))
            c.execute("INSERT INTO labels(id,stock_id,dl_grade,verdict,reason,created_at,updated_at) VALUES ('label','gt','S','等待','原GT','old','old')")
            c.commit();self.before=[dict(r) for r in c.execute('SELECT * FROM stocks')];self.gt=[dict(r) for r in c.execute('SELECT * FROM labels')]
        self.client=TestClient(app);self.base='/api/research/intent/cases';self.c=None;self.events={}
    def tearDown(self):self.patch.stop();self.tmp.cleanup()
    def create(self,branch='key_level',entry='retest_reaction',method='price_visual',**kw):
        body=dict(key='key-'+str(len(self.client.get(self.base).json())),origin_kind='instrument',origin_id='s',expected_input_sha256=self.inputsha,direction=kw.pop('direction','long'),location_branch=branch,entry_form=entry,concentration_method=method,experience_scope='experienced' if method=='experienced_visual' else 'regular',**kw)
        r=self.client.post(self.base,json=body);self.assertEqual(r.status_code,200,r.text);self.c=r.json();self.events={};return body
    def bound(self):return dict(expected_revision=self.c['revision'],input_sha256=self.c['input_sha256'])
    def command(self,kind,data,status=200):
        r=self.client.post(self.base+'/'+self.c['id']+'/'+kind,json=self.bound()|data);self.assertEqual(r.status_code,status,r.text)
        if status==200:self.c=r.json()
        return r
    def event(self,kind,a,b,**kw):
        self.command('events',dict(kind=kind,start_bar=a,end_bar=b,note='工程人工标记；质量需条件审核',**kw));eid=self.c['events'][-1]['id'];self.events.setdefault(kind,[]).append(eid);return eid
    def setup_key(self):
        self.event('structure',0,24);self.event('location',0,35,price_low=99,price_high=101)
        for a,b in [(2,3),(8,9),(14,15)]:self.event('test',a,b)
        self.event('breakout',18,18);self.event('run',19,23);self.event('return',25,25)
        if self.c['entry_form']=='retest_reaction':self.event('reaction',25,27)
        else:self.event('ty',26,29);self.event('startup',30,30)
    def criteria(self):
        mapping={'structure':'structure','consumption':'structure','key_tests':'test','concentration':'concentration','visual_quality':'concentration','profile_quality':'concentration','ty':'ty','startup':'startup','prior_breakout':'breakout','noticeable_run':'run','limited_run':'run','return':'return','reaction':'reaction','lean':'lean'}
        return [dict(criterion=r['id'],state='pass',event_refs=self.events[mapping[r['id']]],reason='人工合成条件通过，不是老师GT',source_rule=r['source_rule']) for r in self.c['required']]
    def review(self,criteria=None,status=200):
        from datetime import datetime,timezone
        timing={'state':'pass','evidence_available_at':self.c['created_at'],'decision_at':datetime.now(timezone.utc).isoformat(),'source':'工程fixture冻结后可见','reason':'仅工程研究时间，不是历史当时机会'}
        return self.command('reviews',dict(reviewer='人工工程审核',criteria=criteria or self.criteria(),timing=timing),status)
    def test_reaction_pass_without_ty_research_watch_and_GT_preserved(self):
        self.create();self.setup_key();self.review();self.assertEqual(self.c['decision']['recognition'],'pass');self.assertNotIn('ty',[r['id'] for r in self.c['required']]);self.assertIsNone(self.c['decision']['position_size']);self.command('evaluate',{'save_watch':True});self.assertFalse(self.c['decision']['trade_alert_eligible'])
        with get_connection() as c:
            self.assertEqual(self.before,[dict(r) for r in c.execute('SELECT * FROM stocks')]);self.assertEqual(self.gt,[dict(r) for r in c.execute('SELECT * FROM labels')]);self.assertEqual(c.execute('SELECT count(*) FROM notification_outbox').fetchone()[0],0)
        self.assertEqual((config.CHARTS_DIR/'s.png').read_bytes(),PNG)
    def test_fail_and_unknown_are_real_results(self):
        self.create();self.setup_key();cs=self.criteria();cs[-1]['state']='fail';self.review(cs);self.assertEqual(self.c['decision']['recognition'],'fail');self.command('evaluate',{'save_watch':True},422)
        cs[-1]['state']='unknown';self.review(cs);self.assertEqual(self.c['decision']['recognition'],'unknown')
    def test_unreviewed_breakout_cannot_hide_late_reviewed_event(self):
        self.create();self.setup_key();late=self.event('breakout',28,28);cs=self.criteria();next(x for x in cs if x['criterion']=='prior_breakout')['event_refs']=[late];self.review(cs,422)
    def test_unreviewed_ty_cannot_hide_late_reviewed_ty(self):
        self.create(entry='retest_ty');self.setup_key();late=self.event('ty',31,32);cs=self.criteria();next(x for x in cs if x['criterion']=='ty')['event_refs']=[late];self.review(cs,422)
    def test_selected_valid_ty_chain_and_partial_edit_checks_dependents(self):
        self.create(entry='retest_ty');self.setup_key();self.review();self.assertEqual(self.c['decision']['recognition'],'pass')
        cs=[dict(criterion='ty',state='fail',event_refs=self.events['ty'],reason='人工改判',source_rule=policy.RULES['ty'])];self.review(cs,422)
        # Clear the dependent startup approval together; preserve explicit negative recognition.
        cs.append(dict(criterion='startup',state='unknown',event_refs=self.events['startup'],reason='前驱否定',source_rule=policy.RULES['startup']));self.review(cs);self.assertEqual(self.c['decision']['recognition'],'fail')
    def test_profile_pass_cannot_be_self_granted_and_visual_branch_can_pass(self):
        self.create('concentration','breakout');self.event('structure',0,24);self.event('concentration',2,24,price_low=99,price_high=107);self.event('ty',25,29);self.event('startup',30,30);self.review(status=422)
        self.create('concentration','breakout','experienced_visual');self.event('structure',0,24);self.event('concentration',2,24,price_low=99,price_high=101);self.event('ty',25,29);self.event('startup',30,30);self.review();self.assertEqual(self.c['decision']['recognition'],'pass');self.assertEqual(self.c['input']['profile_kind'],'price_visual_only')
    def test_poc_lean_has_limited_run_ty_and_startup(self):
        self.create('concentration','poc_lean','experienced_visual');self.event('structure',0,17);self.event('concentration',2,17,price_low=99,price_high=101);self.event('breakout',18,18);self.event('run',19,20);self.event('lean',25,25);self.event('ty',26,29);self.event('startup',30,30);self.review(status=422);self.assertEqual(self.c['decision']['recognition'],'unknown');self.assertIn('profile_quality',[r['id'] for r in self.c['required']]);self.assertIn('limited_run',[r['id'] for r in self.c['required']]);self.assertIn('ty',[r['id'] for r in self.c['required']])
    def test_adjacent_touch_and_wrong_count_rejected(self):
        self.create();self.setup_key();a=self.event('test',3,4);cs=self.criteria();next(x for x in cs if x['criterion']=='key_tests')['event_refs']=[self.events['test'][0],a,self.events['test'][1]];self.review(cs,422)
    def test_event_change_invalidates_all_review_and_old_results_kept(self):
        self.create();self.setup_key();self.review();self.command('evaluate',{'save_watch':True});self.event('reaction',26,28,replaces_id=self.events['reaction'][0]);self.assertEqual(self.c['decision']['recognition'],'unknown');self.assertEqual(len(self.c['history']),1);self.command('evaluate',{'save_watch':True},422)
    def test_cutoff_and_reference_and_caller_authority_guards(self):
        body=self.create(cutoff='2026-10-01 13:00:00');self.assertEqual(len(self.c['input']['dataset']['bars']),25);self.command('events',dict(kind='startup',start_bar=25,end_bar=25,note='未来'),422)
        self.event('structure',0,20);self.command('reviews',dict(reviewer='模型',criteria=[dict(criterion='structure',state='pass',event_refs=['foreign'],reason='虚构',source_rule=policy.RULES['structure'])]),422)
        self.command('proposals',dict(model='test',observations='建议结构成立',verified=True),422);self.command('proposals',dict(model='test',observations='建议结构成立'));self.assertEqual(self.c['decision']['recognition'],'unknown')
        self.command('reviews',dict(reviewer='模型',authority='model',criteria=[]),422)
    def test_origin_input_and_chart_and_policy_changes_invalidate(self):
        self.create();self.setup_key();self.review()
        with patch('core.intent.policy.POLICY_VERSION','changed'):
            r=self.client.get(self.base+'/'+self.c['id']).json();self.assertTrue(r['decision']['stale_issues']);self.command('evaluate',{'save_watch':True},409)
        with get_connection() as c:
            d=copy.deepcopy(self.data);d['bars'][0]['Volume']=101;c.execute('UPDATE stocks SET score_card_json=? WHERE id=?',(json.dumps({'input_evidence':{'dataset':d,'sha256':digest(d)}}),'s'));c.commit()
        r=self.client.get(self.base+'/'+self.c['id']).json();self.assertTrue(r['decision']['stale_issues']);self.command('evaluate',{'save_watch':True},409)
    def test_idempotency_migration_and_source_types(self):
        body=self.create();cid=self.c['id'];r=self.client.post(self.base,json=body);self.assertEqual(r.json()['id'],cid)
        body['direction']='short';self.assertEqual(self.client.post(self.base,json=body).status_code,409)
        with get_connection() as c:migrate(c);migrate(c);self.assertEqual(c.execute('SELECT count(*) FROM intent_cases').fetchone()[0],1)
        body.update(key='annotation',origin_kind='annotation',origin_id='gt');r=self.client.post(self.base,json=body);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['direction'],'short');self.assertEqual(r.json()['strategy_mode'] if 'strategy_mode' in r.json() else r.json()['decision']['strategy_mode'],'intent')

    def test_three_historical_tests_can_precede_current_structure(self):
        self.create();self.setup_key();self.event('structure',16,24,replaces_id=self.events['structure'][0]);self.events['structure']=[self.events['structure'][-1]];self.review();self.assertEqual(self.c['decision']['recognition'],'pass')
    def test_key_breakout_and_missing_startup(self):
        self.create(entry='breakout');self.setup_key();self.review();self.assertEqual(self.c['decision']['recognition'],'pass')
        cs=self.criteria();next(x for x in cs if x['criterion']=='startup')['state']='unknown';self.review(cs);self.assertEqual(self.c['decision']['recognition'],'unknown')
    def test_source_and_chart_hash_changes_invalidated(self):
        self.create();self.setup_key();self.review();registry=Path(self.tmp.name)/'registry.json';registry.write_text(json.dumps({'version':'changed','sources':[]}))
        with patch('web.services.intent_research.REGISTRY',registry):self.command('evaluate',{'save_watch':True},409)
        (config.CHARTS_DIR/'s.png').write_bytes(PNG+b'changed');self.command('evaluate',{'save_watch':True},409)
    def test_intent_does_not_inherit_standard_sf3(self):
        with get_connection() as c:
            card=json.loads(c.execute("SELECT score_card_json FROM stocks WHERE id='s'").fetchone()[0]);card['release_phase_evidence']={'reset_required':True};c.execute("UPDATE stocks SET score_card_json=?,sf_grade='3rd' WHERE id='s'",(json.dumps(card),));c.commit()
        self.create();self.setup_key();self.review();self.assertEqual(self.c['decision']['recognition'],'pass');self.assertNotIn('release_phase_evidence',self.c['input'])
    def test_direction_and_region_geometry_are_checked(self):
        self.create(direction='short');self.setup_key();self.review(status=422)
    def test_intent_plan_origin_preserves_mode_direction(self):
        from web.routes.plan_research import capture
        self.create(direction='short');origin=capture('intent',self.c['id']);self.assertEqual(origin['strategy_mode'],'intent');self.assertEqual(origin['analysis_direction'],'short');self.assertEqual(origin['analysis_ref'],self.c['id']);self.assertEqual(origin['input_sha256'],digest(origin['dataset']))

    def test_noncontiguous_price_region_does_not_replace_separate_ty(self):
        self.create('concentration','breakout','experienced_visual');self.event('structure',0,24);self.event('concentration',2,24,price_low=99,price_high=101);self.event('ty',26,29);self.event('startup',30,30)
        cs=self.criteria();next(x for x in cs if x['criterion']=='concentration')['reason']='同价格在2、8、14号三个分离段停留；不当作连续TY'
        self.review(cs);self.assertEqual(self.c['decision']['recognition'],'pass')
        chosen=next(x for x in self.c['reviews'][-1]['criteria'] if x['criterion']=='ty');self.assertEqual(chosen['event_refs'],self.events['ty'])
        next(x for x in cs if x['criterion']=='ty')['event_refs']=self.events['concentration'];self.review(cs,422)

if __name__=='__main__':unittest.main()
