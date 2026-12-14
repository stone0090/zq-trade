"""Offline synthetic pilot with real controller, validation and SQLite receipts."""
import io
import json
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts import gt_ai_pilot_batch as batch

ctl, C = batch.ctl, batch.C


class PilotTests(unittest.TestCase):
    def setUp(self):
        file = tempfile.NamedTemporaryFile()
        self.addCleanup(file.close)
        self.db = sqlite3.connect(file.name, timeout=0)
        self.addCleanup(self.db.close)
        self.runner = Mock()
        for p in (patch.dict(sys.modules, {'scripts.gt_blind_runner': SimpleNamespace(run=self.runner)}),
                  patch.object(ctl, 'exclusions', return_value=[]),
                  patch.object(C, 'blind_packet', side_effect=self.packet)):
            p.start()
            self.addCleanup(p.stop)
        self.offset = 0
        cases = [dict(stock_id=f'secret{i}', entry=dict(
            input_sha=f'{i:064x}', entry_sha=f'{i+10:064x}', bar_number=2,
            time='2024-02-29 10:30:00', direction='long')) for i in range(10)]
        self.plan = dict(version='v1', model=batch.MODEL, cases=cases)
        lock, _, config = ctl.prepare(self.db, self.plan, [])
        self.args = ['--db', file.name, '--lock-sha', ctl.sha(lock), '--cases']
        C.migrate(self.db)
        C.register_version(self.db, 'v1', **config)
        self.db.commit()
        grades = dict(dl='C', pt='A', lk='B', sf='不适用', ty='不适用', dn='不适用')
        self.answer = ctl.encode(dict(grades=grades, evidence={
            d: dict(reason='K1收盘高于开盘', facts=[dict(bar=1, field='Close', value=11)])
            for d in grades}))
        self.runner.return_value = self.answer

    def packet(self, db, sid, entry, *, holdout):
        return dict(market='cn', period='1h', timezone='Asia/Shanghai', direction='long',
                    bars=[dict(time=t, Open=10, High=12, Low=9, Close=11,
                               Volume=int(sid[-1])+self.offset)
                          for t in ('2024-02-29 10:00:00', entry['time'])])

    def invoke(self, cases='1', apply=True):
        out = io.StringIO()
        with patch('sys.stdin', SimpleNamespace(buffer=io.BytesIO(ctl.encode(self.plan)))), \
                patch('sys.stdout', out):
            rc = batch.main(self.args + [cases] + (['--apply'] if apply else []))
        self.assertNotIn('secret', out.getvalue())
        return rc, json.loads(out.getvalue())

    def rows(self):
        return self.db.execute('SELECT status,reason FROM gt_ai_attempts ORDER BY attempt').fetchall()

    def test_preflight_and_limits(self):
        self.assertEqual(self.invoke('1,10', False), (0, {'1':'ready', '10':'ready'}))
        for cases in ('0', '11', '1,1', '1,2,3'):
            self.assertEqual(self.invoke(cases)[0], 1)
        self.args[3] = '0'*64
        self.assertEqual(self.invoke()[0], 1)
        self.runner.assert_not_called()
        self.assertFalse(self.rows())

    def test_registration_and_plan(self):
        for change in (dict(version='v2'), dict(model='other'), dict(cases=self.plan['cases'][:9])):
            with patch.dict(self.plan, change):
                self.args[3] = ctl.sha(ctl.prepare(self.db, self.plan, [])[0])
                self.assertEqual(self.invoke()[0], 1)
        self.runner.assert_not_called()

    def test_config_mismatch(self):
        C.register_version(self.db, 'v2', model=batch.MODEL, prompt_version='other',
                           prompt_sha='a'*64, rules_sha='b'*64)
        self.db.commit()
        self.plan['version'] = 'v2'
        self.args[3] = ctl.sha(ctl.prepare(self.db, self.plan, [])[0])
        self.assertEqual(self.invoke()[0], 1)
        self.runner.assert_not_called()

    def test_independent_receipt(self):
        original = C.read_reference
        writer = []
        def read(db, **key):
            ref = original(db, **key)
            if ref['attempts']:
                writer.append(db)
                if db is not writer[0]:
                    ref['entry'] = {}
            return ref
        with patch.object(C, 'read_reference', side_effect=read):
            self.assertEqual(self.invoke(), (1, {'1':'unverified'}))
        self.assertEqual(self.rows(), [('computed', None)])
        self.assertEqual(self.invoke()[0], 1)
        self.runner.assert_called_once()

    def test_pair_and_replay(self):
        self.assertEqual(self.invoke('10,2'), (0, {'10':'computed', '2':'computed'}))
        self.assertEqual(self.invoke('2')[0], 1)
        self.assertEqual(len(self.rows()), 2)
        calls = self.runner.call_args_list
        self.assertEqual(len({c.args[0] for c in calls}), 2)
        for call in calls:
            self.assertEqual(call.kwargs, dict(timeout=420))
            self.assertNotIn('secret', call.args[0])

    def test_failure_limit(self):
        self.runner.side_effect = [RuntimeError('secret'), b'secret']
        self.assertEqual(self.invoke()[1], {'1':'RUNNER_ERROR'})
        self.assertEqual(self.invoke()[1], {'1':'INVALID_JSON'})
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual(self.runner.call_count, 2)
        self.assertEqual(self.rows(), [('failed','RUNNER_ERROR'), ('failed','INVALID_JSON')])

    def test_unlocked_and_rechecked(self):
        def drift(*args, **kwargs):
            with sqlite3.connect(self.args[1], timeout=0) as db:
                db.execute('BEGIN IMMEDIATE')
                self.offset += 1
            return self.answer
        self.runner.side_effect = drift
        self.assertEqual(self.invoke(), (1, {'1':'rejected'}))
        self.assertEqual(self.offset, 1)
        self.assertFalse(self.rows())
