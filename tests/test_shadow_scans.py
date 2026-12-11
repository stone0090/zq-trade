"""Mode/direction/episode isolation on frozen synthetic inputs; no network."""
import unittest,json,time
from pathlib import Path
from unittest.mock import patch
from test_workflow_fixes import WorkflowFixture
import test_scanner as fixture
from web import config
from web.database import get_db
from web.services import shadow_scans as service
from web.services.analysis_tasks import AnalysisTaskManager
from web.services.opportunities import expire
from web.services.plan_research import digest

class ShadowTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp();config.CHARTS_DIR.mkdir();self.png=config.CHARTS_DIR/'source.png';self.png.write_bytes(fixture.PNG)
        self.dataset=dict(symbol='TEST',market='us',period='1h',cutoff='2026-10-02T19:30:00Z',bars=[dict(id=i,time=f'2026-10-02T{17+i}:30:00Z',Open=100,High=102,Low=99,Close=101,Volume=10) for i in range(3)])
        self.kind='trade';self.n=0
        with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
        self.manager=AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,analyze=self.result)
        self.patches=[patch.object(config,'INTENT_RESEARCH_ENABLED',True),patch('web.services.analysis_tasks.get_task_manager',return_value=self.manager),patch('web.services.market_clock.validate_analysis_time',return_value='closed'),patch('web.services.market_clock.validate_data_time')]
        for p in self.patches:p.start()
    def tearDown(self):
        self.manager.shutdown()
        for p in reversed(self.patches):p.stop()
        super().tearDown()
    def result(self,*args):
        return dict(score_card={'input_evidence':{'dataset':self.dataset,'sha256':digest(self.dataset)}},grades=dict(dl_grade='C' if self.kind=='none' else 'S',pt_grade='A',lk_grade='A',sf_grade='1st',ty_grade='A',dn_grade='A'),market='us',last_price=101,last_data_time=self.dataset['cutoff'],chart_path=str(self.png),engine='fixture',schema_version=1,direction='long')
    def submit(self,modes=('standard','intent'),directions=('long','short'),episode='episode-1',key=None):
        self.n+=1
        # These legacy fixtures test shadow ownership/import semantics. P50's
        # separate suite exercises the normal two-layer entry with full receipts.
        body=dict(key=key or str(self.n),stock_id='s',strategy_modes=list(modes),directions=list(directions),setup_episode_id=episode)
        if 'standard' in modes:
            with get_db() as c:
                service.migrate(c)
                old=c.execute('SELECT request_json FROM research_scan_dispatches WHERE request_key=?',(body['key'],)).fetchone()
            if old:
                original=json.loads(old[0]);body.update(strategy_modes=['intent'],parent_result_id=original['parent_result_id'])
            else:
                batch=self.manager.submit(['s'],purpose='scan',start_worker=False)
                self.manager.run_task(batch['task_ids'][0])
                with get_db() as c:parent=c.execute('SELECT id FROM scan_results WHERE task_id=?',(batch['task_ids'][0],)).fetchone()
                body.update(strategy_modes=['intent'],parent_result_id=parent[0])
        r=service.submit(body)
        for _ in range(100):
            r=service.view(r['id'])
            if r['state'] in ('completed','failed'):return r
            if r['standard_task_id']:service.after_standard(r['standard_task_id'])
            time.sleep(.01)
        self.fail('dispatcher did not terminate')
    def rows(self,table,where='1=1'):
        with get_db() as c:return [dict(r) for r in c.execute('SELECT * FROM '+table+' WHERE '+where)]
    def test_full_evidence_slots_and_verified_auction_provenance(self):
        self.dataset.update(market='hk',bar_time_convention='completed_bar_end_exchange_local',includes_closing_auction=True)
        r=self.result();r['market']='hk';r['engine']='rules-research-closed-bars'
        r['score_card']['analysis_metadata']={'engine':r['engine']}
        with get_db() as c:
            c.execute("UPDATE stocks SET market='hk',score_card_json=?,chart_path=?,kline_end_time=?,last_price=101 WHERE id='s'",(json.dumps(r['score_card']),str(self.png),self.dataset['cutoff']))
        with patch('web.services.market_clock.validate_analysis_time',return_value='closed') as checked:
            dispatch=self.submit(modes=('intent',),directions=('long',))
        self.assertEqual(dispatch['state'],'completed')
        self.assertTrue(checked.call_args.kwargs['include_hk_auction'])
        result=json.loads(self.rows('scan_results',"strategy_mode='intent'")[0]['result_json'])
        pipeline=result['observations']['evidence_pipeline']
        self.assertEqual({b['entry_subtype'] for b in pipeline['branches']},{'breakout','retest_ty','retest_reaction','poc_lean'})
        self.assertFalse(pipeline['automatic_pattern_recognition'])
        self.assertEqual(result['observations']['recognition'],'unknown')

    def test_dual_same_cutoff_and_directions_preserve_cache_and_no_intent_outbox(self):
        r=self.submit();self.assertEqual(r['state'],'completed',r)
        signals=self.rows('opportunities','active=1');self.assertEqual(len(signals),3)
        standard=self.rows('scan_results',"strategy_mode='standard'")[0]
        standard_payload=json.loads(standard['result_json'])
        self.assertEqual(standard_payload['score_card']['analysis_metadata']['task_id'],standard['task_id'])
        for t in r['tasks']:
            task=self.rows('research_scan_tasks',"id='"+t['id']+"'")[0]
            frozen=json.loads(task['input_json']);self.assertEqual(frozen['source_result_id'],standard['id'])
            self.assertEqual(frozen['last_data_time'],standard['data_time'])
        before=self.stock();self.submit(modes=('intent',));after=self.stock()
        for k in ('score_card_json','chart_path','sf_grade','analysis_task_id','next_scan_at'):self.assertEqual(before[k],after[k])
        self.assertEqual(len(self.rows('notification_outbox')),1)
        self.assertEqual(self.rows('notification_outbox')[0]['state'],'blocked')
    def test_standard_none_and_release_review_scope_do_not_expire_intent(self):
        self.submit();self.kind='none';self.submit()
        self.assertEqual(len(self.rows('opportunities',"active=1 AND strategy_mode='intent'")),2)
        self.assertEqual(self.rows('opportunities',"active=1 AND strategy_mode='standard'"),[])
        with get_db() as c:expire(c,'s','2026-10-03',strategy_mode='standard')
        self.assertEqual(len(self.rows('opportunities','active=1')),2)
    def test_standard_direction_scopes_are_independent(self):
        self.submit()
        original=self.result
        self.manager.analyze=lambda *args:original(*args)|{'direction':'short'}
        self.submit()
        # Unsupported fresh short output cannot create a standard opportunity
        # or expire the existing long side. Seed an old short row separately
        # to retain the independent-expiry regression without authorizing short.
        standard=self.rows('opportunities',"active=1 AND strategy_mode='standard'")
        self.assertEqual([r['direction'] for r in standard],['long'])
        latest=self.rows('scan_results',"strategy_mode='standard'")[-1]
        self.assertEqual(latest['classification'],'none')
        legacy=dict(standard[0]);legacy.update(id=legacy['id']+'-legacy-short',direction='short')
        with get_db() as c:
            columns=list(legacy)
            c.execute('INSERT INTO opportunities ('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+')',list(legacy.values()))
        self.assertEqual(len(self.rows('opportunities',"active=1 AND strategy_mode='standard'")),2)
        self.kind='none';self.manager.analyze=original;self.submit()
        remaining=self.rows('opportunities',"active=1 AND strategy_mode='standard'")
        self.assertEqual([r['direction'] for r in remaining],['short'])
    def test_restart_interrupts_shadow_tasks_without_publishing(self):
        self.submit()
        with get_db() as c:
            c.execute("UPDATE research_scan_tasks SET state='running' WHERE direction='long'")
            c.execute("UPDATE research_scan_dispatches SET state='frozen'")
        before=len(self.rows('scan_results'));service.recover_interrupted()
        self.assertEqual(len(self.rows('scan_results')),before)
        self.assertEqual(self.rows('research_scan_tasks',"direction='long'")[0]['state'],'interrupted')
        self.assertEqual(self.rows('research_scan_dispatches')[0]['state'],'failed')
    def test_cancelled_standard_parent_does_not_leave_pending_shadow(self):
        with patch.object(self.manager,'start'):
            request=service.submit(dict(key='cancel-parent',stock_id='s',strategy_modes=['standard','intent'],directions=['long'],setup_episode_id='cancel-episode',evaluation_stage='daily_pool'))
        self.assertEqual(request['state'],'pending')
        self.manager.cancel('s')
        current=service.view(request['id'])
        self.assertEqual(current['state'],'failed');self.assertEqual(current['tasks'],[])
    def test_missing_events_do_not_expire_identity_on_overlap_heuristic(self):
        self.submit();self.submit(modes=('intent',),episode='episode-2')
        before={r['id'] for r in self.rows('opportunities',"active=1 AND strategy_mode='intent'")}
        with patch.object(service,'observations',return_value={'adjacent_price_overlaps':[]}):self.submit(modes=('intent',),directions=('long',))
        alive=self.rows('opportunities',"active=1 AND strategy_mode='intent'")
        self.assertEqual({r['id'] for r in alive},before)
        self.assertTrue(all(r['validity']=='unknown' for r in alive))
        result=json.loads(self.rows('scan_results',"strategy_mode='intent'")[-1]['result_json'])
        self.assertEqual(result['classification'],'research_review')
        self.assertEqual(result['observations']['event_chain']['code_validation'],'unknown')
    def test_policy_change_requalifies_same_identity_without_outbox_or_new_discovery(self):
        self.submit();before=self.rows('opportunities',"strategy_mode='intent' AND direction='long'")[0]
        with patch.object(service,'POLICY_VERSION','intent-overlap-observations-v2'):
            self.submit(modes=('intent',),directions=('long',))
        after=self.rows('opportunities',"strategy_mode='intent' AND direction='long'")[0]
        self.assertEqual(after['id'],before['id']);self.assertEqual(after['result_id'],before['result_id'])
        self.assertNotEqual(after['latest_result_id'],before['latest_result_id']);self.assertEqual(after['policy_version'],'intent-overlap-observations-v2')
        self.assertEqual(len(self.rows('notification_outbox')),1)
    def test_closed_then_live_keeps_research_blocked_and_first_evidence(self):
        self.submit();first=self.rows('opportunities',"strategy_mode='standard'")[0]
        with patch('web.services.market_clock.validate_analysis_time',return_value='live'):self.submit()
        latest=self.rows('opportunities',"strategy_mode='standard'")[0]
        self.assertEqual(first['result_id'],latest['result_id']);self.assertEqual(latest['validity'],'active')
        self.assertEqual(self.rows('notification_outbox')[0]['state'],'pending')
        self.assertTrue(all(r['validity']=='unknown' for r in self.rows('opportunities',"strategy_mode='intent'")))
    def test_intent_never_inherits_standard_sf3(self):
        self.submit()
        with get_db() as c:c.execute("UPDATE stocks SET sf_grade='3rd' WHERE id='s'")
        before=self.stock();r=self.submit(modes=('intent',));self.assertEqual(r['state'],'completed')
        result=json.loads(self.rows('scan_results',"strategy_mode='intent'")[-1]['result_json'])
        self.assertEqual(result['grades'],{});self.assertNotIn('release_phase_evidence',result['score_card'])
        self.assertEqual(self.stock()['sf_grade'],'3rd');self.assertEqual(before['score_card_json'],self.stock()['score_card_json'])
    def test_idempotence_and_archive_stop_all_modes_intentionally(self):
        first=self.submit(key='fixed');second=self.submit(key='fixed');self.assertEqual(first['id'],second['id'])
        with self.assertRaises(ValueError):self.submit(key='fixed',episode='another')
        with get_db() as c:expire(c,'s','2026-10-03')
        self.assertEqual(self.rows('opportunities','active=1'),[])
    def test_migration_preserves_explicit_legacy_intent_identity(self):
        self.submit()
        original=self.rows('opportunities',"strategy_mode='intent' AND direction='short'")[0]
        with get_db() as c:
            c.execute("UPDATE scan_results SET strategy_mode='standard',policy_version='legacy' WHERE id=?",(original['result_id'],))
            c.execute("UPDATE opportunities SET strategy_mode='standard',policy_version='legacy',setup_episode_id='legacy-other' WHERE id=?",(original['id'],))
            from web.services.scan_schema import migrate
            migrate(c)
        restored=self.rows('opportunities',"id='"+original['id']+"'")[0]
        self.assertEqual(restored['strategy_mode'],'intent');self.assertEqual(restored['setup_episode_id'],'episode-1')
    def test_future_or_corrupted_input_fails_shadow_without_erasing_standard(self):
        self.submit();self.dataset['bars'][-1]['time']='2026-10-03T19:30:00Z'
        # Test an independently frozen corrupt task, not a caller-provided decision.
        with get_db() as c:
            t=c.execute('SELECT * FROM research_scan_tasks LIMIT 1').fetchone();body=json.loads(t['input_json']);body['dataset']=self.dataset
            c.execute("UPDATE research_scan_tasks SET state='queued',input_json=?,input_sha256=? WHERE id=?",(json.dumps(body),digest(body),t['id']))
        service.run_task(t['id']);self.assertEqual(self.rows('research_scan_tasks',"id='"+t['id']+"'")[0]['state'],'failed')
        self.assertEqual(len(self.rows('opportunities',"active=1 AND strategy_mode='standard'")),1)
