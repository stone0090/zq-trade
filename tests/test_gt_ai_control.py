"""Only synthetic, temporary SQLite databases."""
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from scripts import gt_ai_control as ctl
from tests import test_gt_ai_labels as fixture


class ControlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.db = root / 'fixture #?.sqlite'
        f = fixture.TestAI()
        self.addCleanup(f.doCleanups)
        f.setUp()
        with sqlite3.connect(self.db) as dest:
            f.db.backup(dest)
        dest.close()
        self.plan_path = root / 'plan.json'
        self.plan = dict(version='v1', model='synthetic',
                         cases=[dict(stock_id=f.sid, entry=f.entry)])
        self.plan_path.write_bytes(ctl.encode(self.plan))
        self.args = ['--db', str(self.db), '--plan', str(self.plan_path)]
        self.files = []
        for i in range(4):
            folder = root / 'gt-holdout' / str(i)
            folder.mkdir(parents=True)
            path = folder / 'exclusion.json'
            cases = [dict(id=str(uuid4()), market_sha=ctl.sha(str(j).encode()))
                     for j in range(i, 93, 4)]
            path.write_bytes(ctl.encode(dict(batch_id=str(i), sample_usage='test', cases=cases)))
            self.files.append(path)
        pin = patch.object(ctl, '_EXCLUSION_SHA', self.digest())
        pin.start()
        self.addCleanup(pin.stop)
        self.before = self.db.read_bytes()
        self.lock = ctl.run(self.args)
        self.info = json.loads(self.lock)['cases'][0]
        self.case = self.args + ['--case', '1', '--lock-sha', ctl.sha(self.lock)]
        self.answer = root / 'answer.json'
        self.grades = dict(dl='C', pt='A', lk='B', sf='不适用', ty='不适用', dn='不适用')
        evidence = {dim: dict(reason='K2收盘价', facts=[dict(bar=2, field='Close', value=11)])
                    for dim in self.grades}
        self.answer.write_bytes(ctl.encode(dict(grades=self.grades, evidence=evidence)))
        self.submit = self.case + ['--answer', str(self.answer), '--packet-sha', self.info['packet_sha']]

    def digest(self):
        return ctl.sha(b''.join(p.read_bytes() for p in self.files))

    def reject(self, args):
        with patch('sys.stderr', new_callable=io.StringIO) as err:
            self.assertEqual(ctl.main(args), 1)
            self.assertEqual(err.getvalue(), 'GT control rejected request\n')

    def read(self):
        return json.loads(ctl.run(self.case + ['--read']))

    def test_read_only_then_apply_once(self):
        self.assertEqual(ctl.run(self.args), self.lock)
        rendered = ctl.run(self.case)
        self.assertEqual(ctl.sha(rendered), self.info['render_sha'])
        self.assertIn(b'"market":"CN"', rendered)
        self.assertNotIn(self.plan['cases'][0]['stock_id'].encode(), rendered)
        self.assertNotIn(b'SYNTH', rendered)
        self.assertTrue(json.loads(ctl.run(self.submit))['dry_run'])
        self.assertEqual(self.read()['status'], 'not_computed')
        self.assertEqual(self.db.read_bytes(), self.before)
        ref = json.loads(ctl.run(self.submit + ['--apply']))
        self.assertEqual(ref, self.read())
        self.assertEqual(ref['grades'], self.grades)
        self.assertEqual(ref['config']['prompt_version'], 'gt-blind-p2')
        self.reject(self.submit + ['--apply'])
        self.assertEqual(self.read(), ref)

    def test_p1_read_only(self):
        config = dict(fixture.CONFIG, prompt_version='gt-blind-p1')
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        with db:
            ctl.C.migrate(db)
            ctl.C.register_version(db, 'v1', **config)
        before = self.db.read_bytes()
        lock = ctl.encode(dict(json.loads(self.lock), **config))
        case = self.case[:-1] + [ctl.sha(lock)]
        ref = json.loads(ctl.run(case + ['--read']))
        self.assertTrue(config.items() <= ref['config'].items())
        self.reject(self.case + ['--read'])
        submit = case + self.submit[len(self.case):]
        self.reject(submit)
        self.reject(submit + ['--apply'])
        self.assertEqual(self.db.read_bytes(), before)

    def test_short_input_rejects_dl_s(self):
        answer = json.loads(self.answer.read_bytes())
        answer['grades'] = fixture.GRADES
        self.answer.write_bytes(ctl.encode(answer))
        self.reject(self.submit)
        self.reject(self.submit + ['--apply'])
        self.assertEqual(self.db.read_bytes(), self.before)

    def test_invalid_dl_after_gate(self):
        for dl in ('A', 'B', '未形成', '不适用', 'C'):
            result = dict(grades=dict(fixture.GRADES, dl=dl), evidence=fixture.PROOF)
            with self.subTest(dl=dl), patch.object(ctl.G, 'validate', return_value=result):
                self.reject(self.submit)
                self.reject(self.submit + ['--apply'])
        self.assertEqual(self.db.read_bytes(), self.before)

    def test_modes_and_pins(self):
        for args in (self.args + ['--case', '1'], self.case + ['--apply'],
                     self.submit + ['--read'], self.submit[:-2],
                     self.submit[:-1] + ['bad', '--apply'], self.case[:-1] + ['bad'],
                     self.case + ['--case', '1'], self.case[:-3] + ['0'] + self.case[-2:],
                     self.case[:-3] + ['2'] + self.case[-2:]):
            self.reject(args)
        self.plan['version'] = 'v2'
        self.plan_path.write_bytes(ctl.encode(self.plan))
        self.reject(self.submit + ['--apply'])
        self.plan['cases'] *= 2
        self.plan_path.write_bytes(ctl.encode(self.plan))
        self.reject(self.args)
        self.assertEqual(self.db.read_bytes(), self.before)

    def test_wrong_registered_config(self):
        db = sqlite3.connect(self.db)
        with db:
            ctl.C.migrate(db)
            ctl.C.register_version(db, 'v1', **fixture.CONFIG)
        db.close()
        self.reject(self.submit + ['--apply'])

    def test_invalid_answer_and_rollback(self):
        raw = self.answer.read_bytes()
        for bad in (b'{}', raw.replace(b'"value":11', b'"value":11.00000000000000001')):
            self.answer.write_bytes(bad)
            self.reject(self.submit + ['--apply'])
        self.answer.write_bytes(raw)
        with patch.object(ctl.C, 'read_reference', return_value={'status': 'not_computed'}):
            self.reject(self.submit + ['--apply'])
        self.assertEqual(self.db.read_bytes(), self.before)

    def test_exclusions(self):
        path = self.files[0]
        raw = path.read_bytes()
        path.write_bytes(raw + b' ')
        self.reject(self.args)
        for field in ('id', 'market_sha', 'batch_id', 'sample_usage', 'count'):
            batch = json.loads(raw)
            if field == 'count':
                batch['cases'].pop()
            elif field in batch:
                batch[field] = 'wrong'
            else:
                batch['cases'][0][field] = batch['cases'][1][field]
            path.write_bytes(ctl.encode(batch))
            with patch.object(ctl, '_EXCLUSION_SHA', self.digest()):
                self.reject(self.args)
        path.unlink()
        self.reject(self.args)

    def test_hk_closing_auction(self):
        f = fixture.TestAI()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.ds.update(market='hk', timezone='Asia/Hong_Kong')
        f.ds['bars'] = f.ds['bars'][:2]
        for end in ('16:10:00', '16:11:00'):
            f.ds['bars'][1]['time'] = '2025-03-03 ' + end
            f.freeze()
            self.plan['cases'] = [dict(stock_id=f.sid, entry=f.entry)]
            if end == '16:10:00':
                _, packets, _ = ctl.prepare(f.db, self.plan, fixture.HOLDOUT)
                self.assertIn(end.encode(), packets[0][2])
            else:
                with self.assertRaises(ValueError):
                    ctl.prepare(f.db, self.plan, fixture.HOLDOUT)

    def test_market_anchors(self):
        original = ctl.C.blind_packet
        for changes in (dict(period='60m'), dict(timezone='Asia/Hong_Kong'), dict(market='A')):
            with patch.object(ctl.C, 'blind_packet',
                              side_effect=lambda *a, **kw: {**original(*a, **kw), **changes}):
                self.reject(self.args)

    def test_excluded_stock_and_input(self):
        path = self.files[1]
        raw = path.read_bytes()
        case = self.plan['cases'][0]
        for field, value in [('id', case['stock_id']), ('market_sha', case['entry']['input_sha']),
                             ('market_sha', case['entry']['entry_sha'])]:
            batch = json.loads(raw)
            batch['cases'][0][field] = value
            path.write_bytes(ctl.encode(batch))
            with patch.object(ctl, '_EXCLUSION_SHA', self.digest()):
                self.reject(self.args)
