"""Synthetic clocks explicitly used; historical backfill is never live evidence."""
from datetime import datetime,timezone
from unittest.mock import patch
from test_plan_research import PlanTests
from web.services.plan_research import digest


class PreanchorTests(PlanTests):
    def anchored(self,purpose='watch'):
        return self.condition(basis='preanchored_exception',anchor_time='2026-10-02T14:00:00Z',
                              anchor_source='工程预案来源，非老师GT',purpose=purpose)

    def test_actual_saved_before_quote_watch_works(self):
        with patch('web.services.plan_research.utcnow',return_value=datetime(2026,10,2,14,10,tzinfo=timezone.utc)):
            self.create(conditions=[self.anchored()]);self.activate()
        self.quote(bar_closed=False);self.s.tick()
        v=self.s.get(self.pid)
        self.assertEqual(len(v['deliveries']),1)
        self.assertEqual(v['qualification'],'watch_only')
        proof=v['revision']['data']['anchor_provenance']
        self.assertEqual(proof['origin_input_sha256'],v['origin']['input_sha256'])
        self.assertEqual(proof['payload_sha256'],digest({k:x for k,x in v['revision']['data'].items() if k!='anchor_provenance'}))

    def test_backfilled_declared_time_cannot_trigger(self):
        self.create(conditions=[self.anchored()]);self.activate();self.quote(bar_closed=False);self.s.tick()
        v=self.s.get(self.pid);self.assertFalse(v['deliveries'])
        issues=[e['data']['issues'] for e in v['events'] if e['kind']=='evaluation'][-1]
        self.assertTrue(any('服务器实际版本记录' in x for x in issues))

    def test_new_revision_cannot_reuse_old_anchor_proof(self):
        with patch('web.services.plan_research.utcnow',return_value=datetime(2026,10,2,14,10,tzinfo=timezone.utc)):
            self.create(conditions=[self.anchored()]);self.activate()
        old=self.s.get(self.pid)['revision']
        self.cmd('revision',**self.draft(conditions=[self.anchored()],anchor_provenance=old['data']['anchor_provenance']))
        self.activate();self.quote(bar_closed=False);self.s.tick();v=self.s.get(self.pid)
        self.assertFalse(v['deliveries']);self.assertNotEqual(old['id'],v['revision']['id'])
        self.assertNotEqual(old['data']['anchor_provenance']['payload_sha256'],v['revision']['data']['anchor_provenance']['payload_sha256'])

    def test_entry_exception_complete_generic_checks_still_pending(self):
        self.create(conditions=[self.anchored('entry_check')],**self.ready_fields())
        with self.assertRaisesRegex(ValueError,'更强动能'):self.review('entry_ready')
        self.review('watch_only')
        with self.assertRaises(ValueError):self.cmd('state',state='watching',reviewer='tester',source='工程',note='不得绕过提前入场资格')

    def test_ordinary_watch_unchanged(self):
        self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick()
        self.assertEqual(len(self.s.get(self.pid)['deliveries']),1)
