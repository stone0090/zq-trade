"""Offline tests for release inventory, native receipts and SQLite projections."""
import copy
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import verify_rating_parity as parity
from web.services.gt_rating import RELEASE_SHA, active_view_release, current_view_sql, install, record, saved, switch_view


class BasisGoldenTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.active = self.root / 'openspec/changes/p0-phase3-vendor-reseal/golden_basis.json'
        self.archive = self.root / 'openspec/changes/archive'

    def create_golden(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{}', encoding='utf-8')
        return path

    def test_resolve_basis_golden_prefers_active(self):
        self.create_golden(self.archive / '2026-12-13-p0-phase3-vendor-reseal/golden_basis.json')
        self.create_golden(self.active)
        self.assertEqual(parity.resolve_basis_golden(root=self.root), self.active)

    def test_resolve_basis_golden_uses_latest_archive(self):
        latest = self.create_golden(self.archive / '2026-12-13-p0-phase3-vendor-reseal/golden_basis.json')
        self.create_golden(self.archive / '2026-12-01-p0-phase3-vendor-reseal/golden_basis.json')
        self.assertEqual(parity.resolve_basis_golden(root=self.root), latest)

    def test_resolve_basis_golden_missing_reports_active_path(self):
        path = parity.resolve_basis_golden(root=self.root)
        self.assertEqual(path, self.active)
        with self.assertRaises(FileNotFoundError) as error:
            parity.read_json(path, parity.BASIS_GOLDEN_SHA)
        self.assertEqual(Path(error.exception.filename), self.active)

    def test_current_basis_golden_matches_pinned_sha(self):
        self.assertTrue(parity.BASIS_GOLDEN.is_file(), str(parity.BASIS_GOLDEN))
        _, actual_sha = parity.read_json(parity.BASIS_GOLDEN, parity.BASIS_GOLDEN_SHA)
        self.assertEqual(actual_sha, parity.BASIS_GOLDEN_SHA)


class ParityTest(unittest.TestCase):
    def setUp(self):
        bars = [{'time': f'K{index+1}'} for index in range(238)]
        dataset = {'symbol': '601995', 'bars': bars, 'cutoff': bars[-1]['time'], 'period': '1h'}
        value = {'dataset': dataset, 'sha256': parity.digest(dataset)}
        entry = {'bar': 236, 'direction': 'short', 'entry_sha': parity.digest(
            {**dataset, 'bars': bars[:237], 'cutoff': 'K237'})}
        self.receipt = {
            'release': parity.RELEASE, 'input_sha': value['sha256'],
            'prediction': {**entry, 'group': '近两周没机会',
                           'grades': dict(dl='S', pt='B', lk='B', sf='1st', ty='C', dn='不适用')},
            'sf_observation': {**entry, 'sf': '1st'},
            'ty_observation': {**entry, 'ty': 'C', 'span': [225, 232], 'launch': 234},
            'ty_reason': None, 'dn_reason': None, 'basis': {'pt_line': '旧标线'},
            'platform_recovery': {'span': [90, 232]}, 'pt_window': [90, 232],
            'pt_rounds': [[90, 100], [115, 120]],
            'entry_selection': {'trace': [{'effective': True}]},
            'observation_purpose': 'historical_entry',
        }
        self.case = parity.Case(parity.ADJUDICATED_ID, 'sqlite', value, 'fixture.db#input',
                                self.receipt, 'receipt.json', '0'*64, value['sha256'])
        self.approval = {
            'id': self.case.id, 'symbol': '601995', 'input_sha': value['sha256'],
            'entry_sha': entry['entry_sha'], 'entry': 237, 'direction': 'short', 'time': 'K237',
            'library': 'gt', 'window': [165, 234], 'bars': 70, 'grade': 'C', 'note': '人工核对理由',
            'rerated': {'input_sha': value['sha256'], 'prediction': {
                **entry, 'group': '近两周没机会', 'grades': dict.fromkeys(
                    ('pt', 'lk', 'sf', 'ty', 'dn'), '不适用') | {'dl': 'C'}},
                'sf_observation': {**entry, 'sf': '不适用'},
                'ty_observation': {**entry, 'ty': '不适用', 'span': None, 'launch': None},
                'ty_reason': None, 'dn_reason': None},
        }

    def test_strict_native_receipt(self):
        self.assertEqual(parity.compare_native(self.case, copy.deepcopy(self.receipt), parity.RELEASE)['status'], 'equal')
        edits = [
            ('dn_reason', lambda r: r.pop('dn_reason')),
            ('platform_recovery', lambda r: r.pop('platform_recovery')),
            ('basis.pt_line', lambda r: r['basis'].update(pt_line=None)),
            ('pt_window[0]', lambda r: r['pt_window'].reverse()),
            ('pt_rounds[1][0]', lambda r: r['pt_rounds'][1].__setitem__(0, 115.0)),
            ('entry_selection.trace[0].effective', lambda r: r['entry_selection']['trace'][0].update(effective=1)),
            ('observation_purpose', lambda r: r.update(observation_purpose='other')),
            ('adjudication', lambda r: r.update(adjudication={'reason': 'unknown'})),
        ]
        for field, edit in edits:
            with self.subTest(field=field):
                actual = copy.deepcopy(self.receipt)
                edit(actual)
                report = parity.compare_native(self.case, actual, parity.RELEASE)
                self.assertEqual(report['status'], 'different')
                self.assertIn(field, [item['field'] for item in report['differences']])

    def test_release_input_and_entry_bound_independently(self):
        release = 'a'*64
        candidate = {**self.receipt, 'release': release}
        self.assertEqual(parity.compare_native(self.case, candidate, release)['status'], 'equal')
        with self.assertRaisesRegex(ValueError, 'Release SHA'):
            parity.compare_native(self.case, candidate, parity.RELEASE)
        with self.assertRaisesRegex(ValueError, 'Frozen input SHA'):
            parity.compare_native(self.case, {**candidate, 'input_sha': 'b'*64}, release)
        bad_prediction = {**candidate['prediction'], 'entry_sha': 'c'*64}
        with self.assertRaisesRegex(ValueError, '前缀'):
            parity.compare_native(self.case, {**candidate, 'prediction': bad_prediction}, release)
        self.case.golden = candidate
        with self.assertRaisesRegex(ValueError, 'Release SHA'):
            parity.compare_native(self.case, candidate, release)

    def test_inventory_and_json_cli_offline(self):
        with TemporaryDirectory() as directory, patch.object(parity, 'connect', return_value=sqlite3.connect(':memory:')), \
                patch.object(parity, 'collect_inventory', return_value=[self.case]), \
                patch.object(parity, 'BATCH_COUNTS', {'sqlite': 1}), \
                patch.object(parity, 'candidate_replay') as replay:
            output = Path(directory) / 'inventory.json'
            self.assertEqual(parity.main(['--inventory', '--output', str(output)]), 0)
            self.assertEqual(json.loads(output.read_bytes())['inventory']['total'], 1)
            replay.assert_not_called()

    def test_inventory_rejects_count_duplicate_and_input_drift(self):
        with self.assertRaisesRegex(ValueError, 'counts differ'):
            parity.audit_inventory([self.case], {'sqlite': 2})
        with self.assertRaisesRegex(ValueError, 'duplicate id'):
            parity.audit_inventory([self.case, self.case], {'sqlite': 2})
        duplicate = copy.copy(self.case)
        duplicate.id = 'another'
        duplicate.input_path = 'other.json'
        with self.assertRaisesRegex(ValueError, 'duplicate input_sha'):
            parity.audit_inventory([self.case, duplicate], {'sqlite': 2})
        self.case.value['dataset']['bars'][0]['time'] = 'edited'
        with self.assertRaisesRegex(ValueError, 'Frozen input SHA'):
            parity.audit_inventory([self.case], {'sqlite': 1})
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON keys'):
            parity.unique_json('{"id": 1, "id": 2}')

    def test_holdout_seal_rejects_modified_membership(self):
        from hashlib import sha256

        with TemporaryDirectory() as directory:
            root = Path(directory)
            raw = json.dumps({'batch_id': 'batch', 'sample_usage': 'test', 'cases': [{'id': 'sample'}]}).encode()
            (root / 'catalog.json').write_bytes(raw)
            (root / 'exclusion.json').write_bytes(raw)
            seal = sha256()
            for name in ('catalog.json', 'exclusion.json'):
                seal.update(name.encode() + b'\0' + sha256(raw).digest())
            (root / 'seal').write_text(seal.hexdigest())
            self.assertEqual(len(parity.sealed_batch(root, 'batch')[0]), 1)
            (root / 'exclusion.json').write_bytes(raw + b' ')
            with self.assertRaisesRegex(ValueError, 'seal differs'):
                parity.sealed_batch(root, 'batch')

    def fixture_library(self, db, case, reply):
        db.row_factory = sqlite3.Row
        db.executescript('''
            CREATE TABLE stocks(id TEXT PRIMARY KEY, symbol, symbol_name, market, end_date,
                status, created_at, updated_at, analyzed_at, kline_end_time, is_gt_sample,
                sample_purpose, score_card_json);
            CREATE TABLE gt_analysis_inputs(stock_id, cutoff, original_sha256, evidence_json);
        ''')
        ds = case.value['dataset']
        db.execute('INSERT INTO stocks VALUES (?,?,NULL,NULL,NULL,NULL,NULL,NULL,NULL,?,1,NULL,?)',
                   (case.id, case.symbol, ds['cutoff'], json.dumps({'input_evidence': case.value})))
        install(db)
        record(None, case.id, case.value, {**reply, 'release': RELEASE_SHA}, connection=db)
        case.stored = dict(db.execute('SELECT * FROM gt_current_ratings').fetchone())

    def test_named_adjudication_projection_and_drift(self):
        reply = parity.approved_reply(self.case, self.receipt, self.approval)
        with closing(sqlite3.connect(':memory:')) as source, closing(sqlite3.connect(':memory:')) as target:
            self.fixture_library(source, self.case, reply)
            parity.isolated_library(source, target)
            expected_view = parity.library_row(source, self.case.id)
            result = parity.project_case(self.case, {**self.receipt, 'release': RELEASE_SHA}, self.approval, expected_view, target)
            self.assertEqual(result['status'], 'equal')
            self.assertEqual(result['basis']['marks']['dl_review'], [164, 233])
            old = json.loads(self.case.stored['result_json'])
            old['adjudication']['source'] = 'another source'
            self.case.stored['result_json'] = json.dumps(old)
            result = parity.project_case(self.case, {**self.receipt, 'release': RELEASE_SHA}, self.approval, expected_view, target)
            self.assertIn('storage.result_json.adjudication.source', [d['field'] for d in result['differences']])
            for field, bad in [('window', [164, 233]), ('entry_sha', 'x'), ('input_sha', 'x')]:
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'does not bind'):
                    parity.approved_reply(self.case, self.receipt, {**self.approval, field: bad})
            self.case.id = 'other'
            with self.assertRaisesRegex(ValueError, 'No projection override'):
                parity.approved_reply(self.case, self.receipt, self.approval)

    def test_dl_boundary_admission_and_projection_difference(self):
        self.case.id = 'fixture-zts'
        self.case.value['dataset']['symbol'] = 'ZTS'
        self.case.value['sha256'] = parity.digest(self.case.value['dataset'])
        self.receipt['input_sha'] = self.case.value['sha256']
        dataset = self.case.value['dataset']
        entry_sha = parity.digest({**dataset, 'bars': dataset['bars'][:237], 'cutoff': 'K237'})
        self.receipt['prediction']['entry_sha'] = entry_sha
        self.receipt['sf_observation']['entry_sha'] = entry_sha
        self.receipt['ty_observation']['entry_sha'] = entry_sha
        self.receipt.pop('platform_recovery')
        self.receipt['dl_boundary'] = {'start': 200, 'end': 235}
        with closing(sqlite3.connect(':memory:')) as source, closing(sqlite3.connect(':memory:')) as target:
            self.fixture_library(source, self.case, self.receipt)
            parity.isolated_library(source, target)
            expected_view = parity.library_row(source, self.case.id)
            outcome = parity.project_case(self.case, {**self.receipt, 'release': RELEASE_SHA}, None, expected_view, target)
            self.assertEqual(outcome['status'], 'equal')
            self.assertFalse(outcome['stored_dl_boundary'])
            candidate = {**copy.deepcopy(self.receipt), 'release': RELEASE_SHA}
            candidate['prediction']['group'] = '近一周有机会'
            outcome = parity.project_case(self.case, candidate, None, expected_view, target)
            self.assertEqual(outcome['status'], 'different')
            self.assertIn('library.conclusion', [d['field'] for d in outcome['differences']])

    def test_guard_denies_open_stat_import_and_symlink(self):
        with TemporaryDirectory() as directory:
            command = """
import os, pathlib, sys
sys.path.insert(0, sys.argv[1])
import verify_rating_parity as p
root = pathlib.Path(sys.argv[2])
denied = root / 'denied'
denied.mkdir()
alias = root / 'alias'
alias.symlink_to(denied)
p.FORBIDDEN = (denied,)
hits = p.install_path_guard()
for call in (lambda: open(denied / 'nonexistent'), lambda: os.stat(alias),
             lambda: sys.audit('import', 'probe', str(denied / 'probe.py'), None, None, None)):
    try:
        call()
    except PermissionError:
        continue
    raise AssertionError('path guard did not deny probe')
assert [v['event'] for v in hits] == ['open', 'os.stat', 'import'], hits
"""
            result = subprocess.run([sys.executable, '-I', '-B', '-c', command,
                                     str(parity.ROOT / 'scripts'), directory], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_migration_atomic_preload_idempotence_and_rollback(self):
        from scripts import migrate_rating_release as migration

        reply = parity.approved_reply(self.case, self.receipt, self.approval)
        with TemporaryDirectory() as directory, closing(sqlite3.connect(Path(directory) / 'drill.db')) as db:
            database = Path(directory) / 'drill.db'
            self.fixture_library(db, self.case, reply)
            self.assertEqual(active_view_release(db), RELEASE_SHA)
            row = json.loads(self.case.stored['result_json'])
            row['release'] = parity.RELEASE
            db.execute('UPDATE gt_current_ratings SET release=?,result_json=?', (parity.RELEASE, json.dumps(row)))
            switch_view(db, parity.RELEASE)
            db.commit()
            old_sql = current_view_sql(db)
            approved = [[self.case.id, self.case.value['sha256'], self.case.source_sha,
                         self.case.value['dataset']['cutoff'], row]]
            with patch.object(migration, 'EXPECTED_ROWS', 1), patch.object(migration, 'BOUNDARIES', {}), \
                    patch.object(migration, 'APPROVED_PROJECTION_SHA', parity.digest(approved)), \
                    patch.object(migration, 'snapshot_from_connection', return_value=self.case.value):
                db.execute('UPDATE gt_current_ratings SET result_json=? WHERE release=?',
                           (json.dumps({**row, 'unapproved': True}), parity.RELEASE))
                db.commit()
                with self.assertRaisesRegex(ValueError, 'approved GT projections'):
                    migration.migrate(database)
                self.assertEqual(current_view_sql(db), old_sql)
                db.execute('UPDATE gt_current_ratings SET result_json=? WHERE release=?',
                           (json.dumps(row), parity.RELEASE))
                db.commit()
                # Force failure during view creation after the candidate rows were staged.
                with patch.object(migration, 'switch_view', side_effect=sqlite3.OperationalError('DDL failed')):
                    with self.assertRaisesRegex(sqlite3.OperationalError, 'DDL failed'):
                        migration.migrate(database)
                self.assertEqual(current_view_sql(db), old_sql)
                self.assertEqual(db.execute('SELECT count(*) FROM gt_current_ratings').fetchone()[0], 1)
                for expected in (1, 0):
                    self.assertEqual(migration.migrate(database)['inserted'], expected)
                    rating = saved(database, self.case.id, self.case.value['sha256'])
                    self.assertEqual(rating, {**row, 'release': RELEASE_SHA})
                migration.migrate(database, rollback=parity.RELEASE)
                self.assertEqual(current_view_sql(db), old_sql)
                self.assertEqual(saved(database, self.case.id, self.case.value['sha256']), row)
                with closing(sqlite3.connect(database)) as restarted:
                    statements = []
                    restarted.set_trace_callback(statements.append)
                    install(restarted)
                    self.assertEqual(current_view_sql(restarted), old_sql)
                    self.assertEqual(active_view_release(restarted), parity.RELEASE)
                    self.assertFalse(any('DROP VIEW' in sql or 'CREATE VIEW' in sql for sql in statements))
                db.execute("UPDATE gt_current_ratings SET result_json=json_set(result_json,'$.prediction.group','bad') "
                           'WHERE release=?', (RELEASE_SHA,))
                db.commit()
                with self.assertRaisesRegex(ValueError, 'Resealed projection differs'):
                    migration.migrate(database)
                self.assertEqual(current_view_sql(db), old_sql)
                db.execute('UPDATE gt_current_ratings SET result_json=? WHERE release=?',
                           (json.dumps({**row, 'release': RELEASE_SHA}), RELEASE_SHA))
                db.execute('UPDATE gt_current_ratings SET input_sha=? WHERE release=?', ('f'*64, RELEASE_SHA))
                db.commit()
                with self.assertRaisesRegex(ValueError, 'uniquely bound'):
                    migration.migrate(database)
                self.assertEqual(current_view_sql(db), old_sql)
                self.assertEqual(db.execute('SELECT input_sha FROM gt_current_ratings WHERE release=?',
                                            (RELEASE_SHA,)).fetchall()[0][0], 'f'*64)
                db.execute('UPDATE gt_current_ratings SET input_sha=? WHERE release=?',
                           (self.case.value['sha256'], RELEASE_SHA))
                db.execute('INSERT INTO gt_current_ratings SELECT stock_id,release,?,source_sha,cutoff,result_json '
                           'FROM gt_current_ratings WHERE release=?', ('duplicate', RELEASE_SHA))
                db.commit()
                with self.assertRaisesRegex(ValueError, 'uniquely bound'):
                    migration.migrate(database)
                self.assertEqual(current_view_sql(db), old_sql)

    def test_migration_recomputes_ordinary_sample_digests(self):
        from scripts import migrate_rating_release as migration

        self.case.id = 'e0b7df56-4eaa-11ed-bdc3-0242ac120002'
        dataset = self.case.value['dataset']
        dataset['symbol'] = 'ORDINARY'
        input_sha = parity.digest(dataset)
        self.case.value['sha256'] = self.case.source_sha = self.receipt['input_sha'] = input_sha
        entry_sha = parity.digest({**dataset, 'bars': dataset['bars'][:237], 'cutoff': 'K237'})
        for field in ('prediction', 'sf_observation', 'ty_observation'):
            self.receipt[field]['entry_sha'] = entry_sha
        self.receipt.pop('platform_recovery')
        for key, bad, message in [('input_sha', 'f'*64, 'Frozen input SHA differs'),
                                  ('entry_sha', 'e'*64, 'Frozen entry SHA or selection differs')]:
            with self.subTest(key=key), TemporaryDirectory() as directory:
                database = Path(directory) / 'drill.db'
                with closing(sqlite3.connect(database)) as db:
                    self.fixture_library(db, self.case, self.receipt)
                    row = json.loads(self.case.stored['result_json'])
                    row['release'] = parity.RELEASE
                    if key == 'entry_sha':
                        row['record'] = row['prediction']['entry_sha'] = bad
                    db.execute('UPDATE gt_current_ratings SET release=?,input_sha=?,result_json=?',
                               (parity.RELEASE, bad if key == 'input_sha' else input_sha, json.dumps(row)))
                    switch_view(db, parity.RELEASE)
                    db.commit()
                    with patch.object(migration, 'EXPECTED_ROWS', 1), \
                            patch.object(migration, 'snapshot_from_connection', return_value=self.case.value):
                        with self.assertRaisesRegex(ValueError, message):
                            migration.migrate(database)
                    self.assertEqual(active_view_release(db), parity.RELEASE)
                    self.assertEqual(db.execute('SELECT count(*) FROM gt_current_ratings').fetchone()[0], 1)

    def test_holdout_release_order(self):
        from core.rating_engine.legacy_releases import LK_RELEASE_SHA, SF_RELEASE_SHA, TY_RELEASE_SHA
        from web.routes import gt_holdout

        with TemporaryDirectory() as directory, patch.object(gt_holdout.config, 'DATA_DIR', Path(directory)):
            batch = 'fixture'
            self.assertIsNone(gt_holdout.rating_release(batch))
            exclusion = Path(directory) / 'gt-holdout' / batch / 'exclusion.json'
            exclusion.parent.mkdir(parents=True)
            ident, other = self.case.id, 'second-fixture'
            value, prediction = self.case.value, self.receipt['prediction']
            exclusion.write_text(json.dumps({'batch_id': batch, 'sample_usage': 'test', 'cases': [
                {'id': key, 'market_sha': value['sha256']} for key in (ident, other)]}))
            for release in (LK_RELEASE_SHA, SF_RELEASE_SHA, TY_RELEASE_SHA, parity.RELEASE, RELEASE_SHA):
                path = Path(directory) / 'gt_rating_results' / release / f'{batch}.json'
                path.parent.mkdir(parents=True)
                inputs = path.parent / 'presentation-inputs' / path.name
                inputs.parent.mkdir()
                path.write_text('{}')
                fallback = gt_holdout.rating_release(batch)
                self.assertNotEqual(fallback, release)
                row = {'release': release, 'input_sha': value['sha256'], 'prediction': prediction}
                rows = {ident: row, other: row}
                path.write_text(json.dumps(rows))
                self.assertEqual(gt_holdout.rating_release(batch), fallback)
                inputs.write_text(json.dumps({ident: value}))
                self.assertEqual(gt_holdout.rating_release(batch), fallback)
                inputs.write_text(json.dumps({ident: value, other: value}))
                self.assertEqual(gt_holdout.rating_release(batch), release)
            for bad in ({'release': parity.RELEASE}, {'input_sha': 'f'*64},
                        {'prediction': {**prediction, 'entry_sha': 'f'*64}}):
                path.write_text(json.dumps({**rows, other: {**row, **bad}}))
                self.assertEqual(gt_holdout.rating_release(batch), parity.RELEASE)
            path.write_text(json.dumps(rows))
            inputs.write_text(json.dumps({ident: value, other: {**value, 'dataset': {**value['dataset'], 'bars': []}}}))
            self.assertEqual(gt_holdout.rating_release(batch), parity.RELEASE)

    def test_manifest_digest_precedes_rating_runtime(self):
        from core.rating_engine import manifest, pipeline

        started = False

        def runtime(*args, **kwargs):
            nonlocal started
            started = True
            return {}

        def file_digest(path):
            if started:
                raise PermissionError('Runtime resource guard is active')
            return 'a'*64

        request = {'cases': [['fixture', self.case.value['dataset'], False]], 'forbid': False}
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(request))), \
                patch.object(sys, 'stdout', io.StringIO()) as output, \
                patch.object(manifest, 'file_sha256', side_effect=file_digest), \
                patch.object(manifest, 'verify_manifest', return_value={}), \
                patch.object(pipeline, 'build_runtime', side_effect=runtime), \
                patch.object(pipeline, 'evaluate_market', return_value=self.receipt):
            parity.candidate_child()
        report = json.loads(output.getvalue())
        self.assertEqual(report['manifest_sha'], 'a'*64)
        self.assertEqual(report['results']['fixture']['receipt'], self.receipt)


if __name__ == '__main__':
    unittest.main()
