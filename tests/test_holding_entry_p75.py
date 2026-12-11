"""Synthetic interval counterexamples, not quotes or teacher GT."""
import json, tempfile, unittest, uuid, sqlite3
from pathlib import Path
from unittest.mock import patch
from web.services.holding_research import Store, holding_extrema

def t(hour, minute=0):return f'2026-10-04T{hour:02}:{minute:02}:00Z'
def bar(start, end, high=160, low=90, label='end', id=0):
    return dict(id=id,time=start if label=='start' else end,bar_start=start,bar_end=end,
                time_label=label,closed=True,open=100,high=high,low=low,close=100)

class EntryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.db')
        self.net=patch('requests.sessions.Session.request',side_effect=AssertionError('No external requests'))
        self.net.start()
    def tearDown(self):self.net.stop();self.tmp.cleanup()
    def lot(self,direction='long',entry_time=None,**kw):
        self.lid=self.s.command(str(uuid.uuid4()),'lot',dict(symbol='P75-SYNTHETIC',market='us',
            direction=direction,style='trend',currency='USD',entry=100,
            initial_stop=90 if direction=='long' else 110,quantity=10,
            entry_time=entry_time or t(0,30),source='P75工程合成，非GT',**kw))['lot_id']
    def command(self,kind,**data):
        return self.s.command(str(uuid.uuid4()),kind,dict(lot_id=self.lid,
            expected_version=self.s.get(self.lid)['version'],**data))
    def obs(self,bars,cutoff=None):
        self.command('observation',bars=bars,cutoff=cutoff or t(1),source='P75合成',
                     quote_status='verified',quote_time=cutoff or t(1))
        return self.s.get(self.lid)
    def test_crossing_both_labels_and_directions(self):
        for label in ('start','end'):
            for direction in ('long','short'):
                self.lot(direction);b=bar(t(0),t(1),high=160,low=40,label=label)
                v=self.obs([b]);o=v['latest_observation']['data']
                self.assertIsNone(o['peak_r']);self.assertIsNone(o['ttp_reference'])
                self.assertEqual(o['reliable_peak'],100)
                self.assertEqual(v['management_scope']['gate_state'],'unknown')
                self.assertEqual(v['events'][-1]['data']['bars'],[b])
                self.assertTrue(o['peak_coverage']['gaps'])
    def test_unknown_semantics_no_legacy_extrema(self):
        self.lot();b=bar(t(0),t(1));b={k:v for k,v in b.items() if k not in ('bar_start','bar_end','time_label','closed')}
        v=self.obs([b]);self.assertIsNone(v['latest_observation']['data']['peak'])
        c=sqlite3.connect(self.s.path);c.execute('DROP TRIGGER immutable_events_update')
        raw=json.loads(c.execute('SELECT data FROM events').fetchone()[0]);raw.update(peak=160,peak_r=6,ttp_reference=138.4,gate_state='above')
        c.execute('UPDATE events SET data=?',(json.dumps(raw),));c.commit();c.close()
        self.s.connect().close();before=self.s.export();v=self.s.get(self.lid)
        self.assertEqual(v['events'][-1]['data']['peak_r'],6)
        self.assertIsNone(v['latest_observation']['data']['peak_r']);self.assertEqual(before,self.s.export())
    def test_exact_start_boundary_complete(self):
        for direction in ('long','short'):
            for label in ('start','end'):
                self.lot(direction,entry_time=t(0))
                v=self.obs([bar(t(0),t(1),high=160,low=40,label=label)])
                o=v['latest_observation']['data'];self.assertEqual(o['peak_r'],6)
                self.assertEqual(v['management_scope']['gate_state'],'above')
                self.assertAlmostEqual(o['ttp_reference'],138.4 if direction=='long' else 61.6)
    def test_exact_end_boundary_excludes_pre_entry(self):
        self.lot(entry_time=t(1))
        v=self.obs([bar(t(0),t(1)),bar(t(1),t(2),high=101,id=1)],t(2))
        self.assertAlmostEqual(v['latest_observation']['data']['peak_r'],.1)
    def test_reliable_lower_bound_survives_gap_and_new_observation(self):
        self.lot();v=self.obs([bar(t(0),t(1)),bar(t(1),t(2),high=130,id=1)],t(2))
        o=v['latest_observation']['data'];self.assertIsNone(o['peak_r']);self.assertEqual(o['reliable_peak_r'],3)
        v=self.obs([bar(t(2),t(3),high=110,id=2)],t(3));o=v['latest_observation']['data']
        self.assertEqual(o['reliable_peak'],130);self.assertIsNone(o['peak_r']);self.assertTrue(o['peak_coverage']['gaps'])
    def test_actual_post_entry_partial_interval_can_complete_coverage(self):
        self.lot();v=self.obs([bar(t(0,30),t(1),high=101)],t(1))
        self.assertEqual(v['latest_observation']['data']['peak_coverage']['state'],'complete')
        self.assertAlmostEqual(v['latest_observation']['data']['peak_r'],.1)
    def test_incomplete_and_inconsistent_buckets_do_not_activate(self):
        for change in ({'closed':False},{'time':t(0)},{'bar_end':t(2)}):
            self.lot(entry_time=t(0));b=bar(t(0),t(1));b.update(change)
            self.assertIsNone(self.obs([b])['latest_observation']['data']['peak_r'])
    def test_complete_history_preserves_prior_peak(self):
        self.lot(entry_time=t(0));self.obs([bar(t(0),t(1),high=160)])
        v=self.obs([bar(t(1),t(2),high=101,id=1)],t(2))
        self.assertEqual(v['latest_observation']['data']['peak_r'],6)
    def test_breakeven_candidate_cannot_be_approved_from_crossing(self):
        self.lot();v=self.obs([bar(t(0),t(1))]);oid=v['latest_observation']['id']
        cid=self.command('candidate',observation_id=oid,type='breakeven',price=100,
            note='synthetic',conditions=dict.fromkeys(('geometry','advantages','flow','activation_context'),True))['event_id']
        with self.assertRaisesRegex(ValueError,'峰值覆盖'):
            self.command('review',candidate_id=cid,state='verified',reviewer='test',source='synthetic',note='test')

    def scoped(self,market,entry,bars,cutoff):
        lot=dict(market=market,direction='long',entry=100,R0=10,entry_time=entry,
            peak_scope=dict(mode='regular_session',source_ref='明确限定常规时段的合成输入，非行情来源验收',acknowledge_extended_excluded=True))
        return holding_extrema(lot,[dict(bars=bars,cutoff=cutoff)])
    def test_cn_lunch_is_not_a_missing_bucket(self):
        a='2026-09-30T11:00:00+08:00';b='2026-09-30T11:30:00+08:00';c='2026-09-30T13:00:00+08:00';d='2026-09-30T14:00:00+08:00'
        o=self.scoped('cn',a,[bar(a,b,high=112),bar(c,d,high=110,id=1)],d)
        self.assertEqual(o['peak_coverage']['state'],'complete');self.assertEqual(o['peak_r'],1.2)
        o=self.scoped('cn',a,[bar(a,b,high=112)],d)
        self.assertIsNone(o['peak_r']);self.assertEqual(o['reliable_peak_r'],1.2)
        self.assertEqual(o['peak_coverage']['gaps'][0]['start'],'2026-09-30T05:00:00+00:00')
    def test_us_overnight_regular_only_does_not_claim_extended_peak(self):
        a='2026-09-30T15:00:00-04:00';b='2026-09-30T16:00:00-04:00';c='2026-10-01T09:30:00-04:00';d='2026-10-01T10:30:00-04:00'
        o=self.scoped('us',a,[bar(a,b,high=120),bar(c,d,high=130,id=1)],d)
        self.assertEqual(o['peak_r'],3);self.assertFalse(o['peak_scope']['extended_hours_included'])
        self.assertFalse(o['peak_scope']['source_scope_independently_verified'])
        self.assertIn('全天风险未核',o['peak_scope']['label'])
        o=self.scoped('us',a,[bar(c,d,high=130,id=1)],d)
        self.assertIsNone(o['peak_r']);self.assertEqual(o['reliable_peak_r'],3)
    def test_us_weekend_excluded_only_in_explicit_regular_scope(self):
        a='2026-10-02T15:00:00-04:00';b='2026-10-02T16:00:00-04:00';c='2026-10-05T09:30:00-04:00';d='2026-10-05T10:30:00-04:00'
        bars=[bar(a,b,high=112),bar(c,d,high=111,id=1)]
        self.assertEqual(self.scoped('us',a,bars,d)['peak_r'],1.2)
        lot=dict(market='us',direction='long',entry=100,R0=10,entry_time=a)
        o=holding_extrema(lot,[dict(bars=bars,cutoff=d)])
        self.assertIsNone(o['peak_r']);self.assertEqual(o['reliable_peak_r'],1.2)
    def test_regular_scope_retains_entry_crossing_gap(self):
        a='2026-09-30T10:00:00+08:00';b='2026-09-30T10:30:00+08:00';c='2026-09-30T11:00:00+08:00'
        self.assertIsNone(self.scoped('cn',b,[bar(a,c)],c)['peak_r'])
    def test_fx_three_r_and_one_r_remain_unknown_with_crossing(self):
        from web.services.ttp_branches import frozen_fx_branch
        for direction in ('long','short'):
            lot=dict(market='fx',direction=direction,style='swing5',entry=100,R0=10,
                entry_time=t(0,30),ttp_branch=frozen_fx_branch('fx_swing3_ht2_'+direction,'fx',direction,'swing5'))
            o=holding_extrema(lot,[dict(bars=[bar(t(0),t(1),high=160,low=40)],cutoff=t(1))])
            self.assertIsNone(o['peak_r']);self.assertIsNone(o['ttp_reference'])
            scope=self.s.management_scope(lot,o['peak_r'])
            self.assertEqual(scope['management_gate'],3);self.assertEqual(scope['gate_state'],'unknown')
    def test_conflicting_bucket_values_are_not_complete(self):
        lot=dict(direction='long',entry=100,R0=10,entry_time=t(0))
        o=holding_extrema(lot,[dict(bars=[bar(t(0),t(1),high=160)],cutoff=t(1)),
            dict(bars=[bar(t(0),t(1),high=130),bar(t(1),t(2),id=1)],cutoff=t(2))])
        self.assertIsNone(o['peak_r']);self.assertIn('同一持仓桶存在冲突极值',o['peak_coverage']['issues'])
    def test_normal_api_keeps_legacy_history_and_projection_separate(self):
        import os
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from web.routes.holding_research import router
        self.lot();v=self.obs([bar(t(0),t(1))]);before=self.s.export()
        app=FastAPI();app.include_router(router)
        with patch.dict(os.environ,{'ZQ_HOLDING_RESEARCH_ENABLED':'1','ZQ_HOLDING_RESEARCH_DB':str(self.s.path)}):
            with TestClient(app) as client:
                r=client.get('/api/research/holdings/'+self.lid);self.assertEqual(r.status_code,200)
                self.assertIsNone(r.json()['latest_observation']['data']['peak_r'])
                self.assertEqual(r.json()['events'][-1]['data']['bars'],v['events'][-1]['data']['bars'])
                self.assertEqual(client.get('/research/holdings').status_code,200)
        self.assertEqual(before,self.s.export())

if __name__=='__main__':unittest.main()
