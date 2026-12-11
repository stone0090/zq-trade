"""Runtime operations use disposable fixtures and mocked OS/network calls only."""
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import cleanup_runtime as cleanup
from scripts import service_ctl as service


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.charts = self.root / 'charts/web'
        self.logs = self.root / 'logs'
        self.charts.mkdir(parents=True)
        self.logs.mkdir()
        (self.root / 'data').mkdir()
        self.db = self.root / 'data/zqtrade.db'
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE TABLE stocks(chart_path TEXT)')
            db.execute('CREATE TABLE scan_results(chart_path TEXT)')
            db.execute('INSERT INTO stocks VALUES (?)', (str(self.charts / 'stock.png'),))
            db.execute('INSERT INTO scan_results VALUES (?)', ('charts/web/scan.png',))
        self.remove = [self.file('charts/web/orphan.png'), self.file('logs/application.log.1'),
                       self.file('logs/old.log'), self.file('logs/debug/session.txt').parent,
                       self.file('logs\\012junk/application.log').parent]
        self.remove += [self.file('data/' + name, old=False) for name in cleanup.TEST_DATABASES]
        self.keep = [self.file('charts/web/stock.png'), self.file('charts/web/scan.png'),
                     self.file('charts/web/recent.png', old=False), self.file('logs/application.log'),
                     self.file('logs/application.log.2', old=False), self.file('logs/notes.txt'),
                     self.file('logs/debug-new/new.txt', old=False), self.db]
        for name in ('gt-rating', 'gt-samples', 'provider_sources', 'other'):
            self.keep.append(self.file(f'charts/web/{name}/old.png'))
        for name in ('gt-evidence', 'normal_quote_cache'):
            self.keep.append(self.file(f'data/{name}/keep.txt'))
        # Set directory ages after writing children.
        for path in self.remove:
            os.utime(path, (time.time() - 172800,) * 2)

    def file(self, name, old=True):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
        if old:
            os.utime(path, (time.time() - 172800,) * 2)
        return path

    def test_default_cli_is_read_only_and_json(self):
        original = self.db.read_bytes()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cleanup.main(['--root', str(self.root), '--json']), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report['mode'], 'dry-run')
        self.assertEqual(report['count'], len(self.remove))
        self.assertTrue(all(not entry['deleted'] for entry in report['entries']))
        self.assertTrue(all(p.exists() for p in self.remove + self.keep))
        self.assertEqual(self.db.read_bytes(), original)

    def test_apply_only_removes_allowlisted_garbage(self):
        original = self.db.read_bytes()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cleanup.main(['--root', str(self.root), '--apply']), 0)
        self.assertTrue(all(not p.exists() for p in self.remove))
        self.assertTrue(all(p.exists() for p in self.keep))
        self.assertEqual(self.db.read_bytes(), original)

    def test_links_and_protected_descendants_are_never_deleted(self):
        (self.charts / 'alias.png').symlink_to(self.keep[0])
        (self.root / 'logs-link').symlink_to(self.logs, target_is_directory=True)
        protected = self.file('logs-old/gt-rating/keep.png')
        cleanup.cleanup(self.root, apply=True)
        self.assertTrue((self.charts / 'alias.png').is_symlink())
        self.assertTrue((self.root / 'logs-link').is_symlink())
        self.assertTrue(protected.exists())

    def test_missing_reference_table_fails_closed(self):
        with sqlite3.connect(self.db) as db:
            db.execute('DROP TABLE scan_results')
        report = cleanup.cleanup(self.root, apply=True)
        self.assertTrue(report['errors'])
        self.assertTrue((self.charts / 'orphan.png').exists())

    def test_unsafe_overrides_and_age(self):
        for path in (self.root / 'data', self.charts / 'gt-rating', Path('/')):
            with self.assertRaises(ValueError):
                cleanup.cleanup(self.root, logs_dir=path)
        for age in (-1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                cleanup.cleanup(self.root, min_age_hours=age)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cleanup.main(['--apply', '--dry-run'])


class ServiceTests(unittest.TestCase):
    def test_clean_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            env = service.build_environment(root, {'ZQ_PORT': '8123', 'ZQ_LOG_DIR': '/discard',
                                                   'PYTHONPATH': '/discard', 'ZQ_INTENT_RESEARCH_ENABLED': '1'})
            self.assertEqual(env['ZQ_PORT'], '8123')
            self.assertEqual(env['ZQ_HOST'], '127.0.0.1')
            self.assertEqual(env['ZQ_PUBLIC_URL'], 'http://100.104.37.20:8000')
            self.assertEqual(env['ZQ_DB_PATH'], str(root / 'data/zqtrade.db'))
            self.assertEqual(env['ZQ_LOG_DIR'], str(root / 'logs'))
            self.assertEqual(env['ZQ_SCHEDULER_ENABLED'], '1')
            for name in ('IMPORT_LABELED_CASES', 'PLAN_RESEARCH_ENABLED', 'HOLDING_RESEARCH_ENABLED'):
                self.assertEqual(env['ZQ_' + name], '0')
            self.assertNotIn('PYTHONPATH', env)
            self.assertNotIn('ZQ_INTENT_RESEARCH_ENABLED', env)

    def test_invalid_environment(self):
        for bad in ('a\nb', 'a\x00b', 'a\x7fb', r'logs\012bad'):
            with self.assertRaises(ValueError):
                service.build_environment(environ={'ZQ_LOG_DIR': bad})
        for port in ('0', '65536', 'abc'):
            with self.assertRaises(ValueError):
                service.build_environment(environ={'ZQ_PORT': port})
        with self.assertRaises(ValueError):
            service.build_environment(environ={'ZQ_PUBLIC_URL': 'file:///bad'})

    def health_response(self, code, payload):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = code
        response.read.return_value = payload
        return response

    def test_health_json_and_command_exit_codes(self):
        cases = [(200, b'{"status":"ok"}', 0), (200, b'{"status":"bad"}', 1),
                 (503, b'{"status":"ok"}', 1), (200, b'invalid', 1),
                 (200, b'[]', 1), (200, b'{}', 1)]
        for code, payload, expected in cases:
            with self.subTest(code=code, payload=payload), patch.object(service, 'build_opener') as opener:
                opener.return_value.open.return_value = self.health_response(code, payload)
                with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(service.main(['health']), expected)
        with patch.object(service, 'build_opener') as opener:
            opener.return_value.open.side_effect = HTTPError('http://local', 500, 'error', {}, None)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(service.main(['health']), 1)

    def test_graceful_restart_contract(self):
        with tempfile.TemporaryDirectory() as temporary:
            env = service.build_environment(temporary, {})
            child = MagicMock(pid=456)
            child.poll.return_value = None
            command = MagicMock(returncode=0, stdout='python scripts/serve.py')
            cwd = MagicMock(returncode=0, stdout='n' + str(Path(temporary).resolve()) + '\n')
            with patch.object(service, 'listener_pids', side_effect=[[123], [], [456]]), \
                    patch.object(service.subprocess, 'run', side_effect=[command, cwd]), \
                    patch.object(service.os, 'kill') as kill, \
                    patch.object(service, 'process_alive', return_value=False), \
                    patch.object(service, 'lock_released', return_value=True), \
                    patch.object(service.subprocess, 'Popen', return_value=child) as popen, \
                    patch.object(service, 'check_health', return_value=(True, 'ok')), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(service.restart(env, Path(temporary)), 0)
                kill.assert_called_once_with(123, signal.SIGTERM)
                self.assertTrue(popen.call_args.kwargs['start_new_session'])
                for name in ('stdin', 'stdout', 'stderr'):
                    self.assertEqual(popen.call_args.kwargs[name], service.subprocess.DEVNULL)

    def test_runtime_lock_release_without_removing_lock_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / 'test.runtime.lock'
            self.assertTrue(service.lock_released(lock))
            with lock.open('wb') as stream:
                service.fcntl.flock(stream, service.fcntl.LOCK_EX | service.fcntl.LOCK_NB)
                self.assertFalse(service.lock_released(lock))
                service.fcntl.flock(stream, service.fcntl.LOCK_UN)
            self.assertTrue(service.lock_released(lock))
            self.assertTrue(lock.exists())

    def test_status_uses_lsof_and_mocked_health(self):
        listeners = MagicMock(returncode=0, stdout='123\n123\n', stderr='')
        files = MagicMock(returncode=0, stdout='python 123 /repo/logs/application.log', stderr='')
        with patch.object(service.subprocess, 'run', side_effect=[listeners, files]) as run, \
                patch.object(service, 'check_health', return_value=(True, 'HTTP 200, status=ok')), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(service.status('127.0.0.1', 8000), 0)
            self.assertIn('application.log', output.getvalue())
            self.assertEqual(run.call_args_list[0].args[0],
                             ['lsof', '-nP', '-iTCP:8000', '-sTCP:LISTEN', '-t'])
            self.assertEqual(run.call_args_list[1].args[0], ['lsof', '-p', '123'])

    def test_shutdown_timeout_never_launches_or_force_kills(self):
        env = service.build_environment(environ={})
        with patch.object(service, 'listener_pids', return_value=[]), \
                patch.object(service, 'lock_released', return_value=False), \
                patch.object(service.time, 'monotonic', side_effect=[0, 16]), \
                patch.object(service.subprocess, 'Popen') as launch, \
                patch.object(service.os, 'kill') as kill:
            with self.assertRaisesRegex(RuntimeError, 'timed out'):
                service.restart(env)
            launch.assert_not_called()
            kill.assert_not_called()


if __name__ == '__main__':
    unittest.main()
