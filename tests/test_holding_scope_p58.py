import hashlib,json,sqlite3,unittest
from test_holding_research import HoldingTests
from web.services.holding_research import encode

class ScopeTests(unittest.TestCase):
    setUp=HoldingTests.setUp
    tearDown=HoldingTests.tearDown
    cmd=HoldingTests.cmd
    make=HoldingTests.make
    obs=HoldingTests.obs

    def test_unsupported_markets_no_generic_three_r(self):
        for market in ('us','hk','cn','fx','futures'):
            self.lot=self.make(market=market,style='swing5',contract='TEST1')
            self.obs(high=160)
            v=self.s.get(self.lot);s=v['management_scope']
            self.assertIsNone(s['management_gate']);self.assertEqual(s['gate_state'],'not_applicable')
            self.assertEqual(s['fixed_target'],150);self.assertEqual(v['protection'],90)
            self.assertEqual(v['remaining'],10);self.assertEqual(v['rule_version'],'research-v1.2')

    def test_frozen_fx_both_directions_threshold_and_fixed_target(self):
        for direction in ('long','short'):
            sign=1 if direction=='long' else -1
            for peak_r,state in ((2.9,'below'),(3,'unresolved_equal'),(3.1,'above')):
                self.lot=self.make(market='fx',style='swing5',direction=direction,initial_stop=100-sign*10,ttp_branch_choice='fx_swing3_ht2_'+direction)
                peak=100+sign*peak_r*10
                self.obs(bars=[{'id':0,'time':'2026-10-04T01:00:00Z','open':100,'high':max(100,peak),'low':min(100,peak),'close':peak}])
                s=self.s.get(self.lot)['management_scope']
                self.assertEqual(s['management_gate'],3);self.assertEqual(s['gate_state'],state)
                self.assertEqual(s['fixed_target'],100+sign*50)

    def test_legacy_observation_retained_but_projection_corrected(self):
        self.lot=self.make(style='swing5');self.obs(high=160)
        # Build an actual old-format immutable ledger fixture in a separate DB.
        c=sqlite3.connect(self.s.path)
        row=c.execute("SELECT seq,data FROM events WHERE lot_id=? AND kind='observation'",(self.lot,)).fetchone()
        legacy=json.loads(row[1]);legacy.pop('management_scope_version');legacy['management_gate']=3;legacy['gate_state']='above'
        legacy['input_sha256']=hashlib.sha256(encode({k:v for k,v in legacy.items() if k!='input_sha256'}).encode()).hexdigest()
        c.execute('DROP TRIGGER immutable_events_update');c.execute('UPDATE events SET data=? WHERE seq=?',(encode(legacy),row[0]));c.commit();c.close()
        self.s.connect().close() # reinstall immutability triggers
        before=self.s.export();v=self.s.get(self.lot)
        self.assertEqual(v['events'][-1]['data'],legacy)
        self.assertEqual(v['management_scope']['gate_state'],'not_applicable')
        self.assertIsNone(v['management_scope']['management_gate'])
        self.assertEqual(before,self.s.export());self.assertEqual(v['protection'],90)
        self.assertTrue(self.s.ttp_issues(v,{'observation_id':v['latest_observation']['id']}))

    def test_trend_reference_remains_five(self):
        self.obs(high=150);s=self.s.get(self.lot)['management_scope']
        self.assertEqual(s['management_gate'],5);self.assertEqual(s['gate_state'],'unresolved_equal');self.assertIsNone(s['fixed_target'])
