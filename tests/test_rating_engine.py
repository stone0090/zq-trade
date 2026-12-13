"""Fast offline contracts for the sealed rating adapter and replay tools."""
import ast
from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from core.rating_engine import config, manifest, pipeline
from core.rating_engine import dl_failed_departure as dl
import sync_rating_bundle as sync
import verify_rating_parity as parity


class Contracts(unittest.TestCase):
    def test_no_web_imports(self):
        for path in (ROOT / 'core/rating_engine').glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                names = ([n.name for n in node.names] if isinstance(node, ast.Import)
                         else [node.module or ''] if isinstance(node, ast.ImportFrom) else [])
                self.assertFalse(any(n == 'web' or n.startswith('web.') for n in names), path)

    def test_entry_and_exports(self):
        entry = runpy.run_path(str(ROOT / 'scripts/gt_rating_dn.py'))
        self.assertEqual(entry['RELEASE_SHA'], config.RELEASE_SHA)
        self.assertNotEqual(config.RELEASE_SHA, config.BASE_RELEASE)
        self.assertIs(entry['MARKET_CANDIDATE'], True)
        self.assertTrue(callable(entry['main']))
        from web.services import dl_failed_departure as shim
        expected = ('occupied_intervals', 'retained_reoccupation', '_reoccupied_older_shelf',
                    'completed_reversal', 'adverse_repricing_before_reoccupation',
                    'adverse_repricing', 'release_without_rebuilt_balance', 'install')
        self.assertEqual(set(shim.__all__), set(expected))
        for name in expected:
            self.assertIs(getattr(shim, name), getattr(dl, name))
        self.assertIs(shim._reoccupied_older_shelf, shim.retained_reoccupation)
        standalone = runpy.run_path(str(Path(dl.__file__)))
        self.assertTrue(all(callable(standalone[n]) for n in expected))

    def test_config(self):
        with patch.dict(os.environ, {'ZQ_RATING_COORD_ROOT': '/tmp/coord',
                'ZQ_RATING_PACKAGES_DIR': '/tmp/packages', 'ZQ_RATING_STRICT_MANIFEST': '1',
                'ZQ_RATING_MANIFEST': '/tmp/release.json'}):
            value = config.RatingEngineConfig()
        self.assertEqual(value.coord_root, Path('/tmp/coord'))
        self.assertEqual(value.packages_dir, Path('/tmp/packages'))
        self.assertEqual(value.manifest_path, Path('/tmp/release.json'))
        self.assertFalse(value.allow_nonrating_drift)
        self.assertEqual(value.patch_path('rating_wire'), value.resolve_coord(config.PATCH_SPECS[2].rel_path))
        self.assertEqual(len(config.PATCH_SPECS), 17)

    def test_intervals(self):
        self.assertEqual(list(dl.occupied_intervals([], 0, 0, 0, 1, 1)), [])
        self.assertEqual(list(dl.occupied_intervals([1,1,4,1,1,1,0], 0, 6, 1, 2, 2)), [[0,1],[3,5]])
        self.assertEqual(list(dl.occupied_intervals([1,1], 0, 1, 1, 2, 2)), [])

    @staticmethod
    def shelf():
        prices = [10.] * 125
        prices[:3] = [14.] * 3
        prices[3] = 5.
        prices[10:20] = [15.] * 10
        prices[36:60] = [20.] * 24
        prices[65] = 5.
        prices[100:106] = [10., 11., 12., 15., 19., 21.]
        return [dict(Open=p, Close=p, High=p+.5, Low=p-.5) for p in prices]

    def test_retained_bounds_and_unit(self):
        self.assertIsNone(dl.retained_reoccupation([], 0, 'long', 0, {'start': 0}))
        self.assertIsNone(dl.retained_reoccupation(self.shelf(), 10, 'long', 9, {'start': 5}))
        bars = self.shelf()
        for b in bars:
            b['High'] = b['Low'] = b['Close']
        self.assertIsNone(dl.retained_reoccupation(bars, 105, 'long', 100, {'start':60}))

    def test_retained_happy_and_rejection(self):
        bars = self.shelf()
        result = dl.retained_reoccupation(bars, 105, 'long', 100, {'start':60})
        self.assertIsNotNone(result)
        self.assertEqual(result['reset_k'], 61)
        self.assertEqual(result['previous_occupation_k'], [[5,10],[21,36]])
        short = [{k: -b[{'High':'Low', 'Low':'High'}.get(k,k)] for k in b} for b in bars]
        self.assertIsNotNone(dl.retained_reoccupation(short, 105, 'short', 100, {'start':60}))
        bars[103]['Close'] = 8
        self.assertIsNone(dl.retained_reoccupation(bars, 105, 'long', 100, {'start':60}))

    def test_repricing_wrapper(self):
        with patch.object(dl, 'adverse_repricing_before_reoccupation', return_value={'start':2}), patch.object(dl, '_reoccupied_older_shelf', return_value=True):
            self.assertIsNone(dl.adverse_repricing([], 0, 'long', 0))
        with patch.object(dl, 'adverse_repricing_before_reoccupation', return_value={'start':2}), patch.object(dl, '_reoccupied_older_shelf', return_value=None):
            self.assertEqual(dl.adverse_repricing([], 0, 'long', 0), {'start':2})

    def test_evaluate_reuses_runtime(self):
        rate = unittest.mock.Mock(return_value={'ok': True})
        self.assertEqual(pipeline.evaluate_market({'period':'1h'}, runtime={'rate':rate}), {'ok':True})
        rate.assert_called_once_with({'period':'1h'}, config.RELEASE_SHA)

    def test_main_emits_only_one_json_line(self):
        output = io.StringIO()
        rate = unittest.mock.Mock(return_value={'prediction': {'label': '冻结'}})
        with patch.object(pipeline, 'build_runtime', return_value={'rate': rate}), patch.object(sys, 'stdin', io.StringIO('{"period":"1h"}\n')), redirect_stdout(output):
            pipeline.main()
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertEqual(json.loads(output.getvalue()), {'prediction': {'label': '冻结'}})
        rate.assert_called_once_with({'period': '1h'}, config.RELEASE_SHA)

    def test_installation_order_and_arguments(self):
        calls = []
        cfg = config.RatingEngineConfig()
        def base_main():
            pass
        def base_rate(market, release):
            return market
        runtime = {'main': base_main, 'rate': base_rate}
        bindings = {}
        def load(path):
            path = Path(path)
            if path == cfg.worker_path:
                return runtime
            name = path.name
            def install(*args):
                calls.append((name, args))
            result = {'install': install, 'bind': install,
                      'candidate': object(), 'retained_platform': object(),
                      'settled_platform_traversal': object(), 'rerate': object()}
            bindings[name] = result
            return result
        with patch.object(pipeline.runpy, 'run_path', side_effect=load):
            self.assertIs(pipeline.build_runtime(cfg, verify=False), runtime)
        self.assertEqual([name for name, args in calls], [
            'retained_gate_family.py', 'quote_prefix.py', 'dl_prior_rotations.py',
            '延续接线.py', '共用门禁.py', 'previous_sf_band_reentry.py',
            'dl_failed_departure.py', 'disjoint_protection.py', 'short_platform.py',
            'pt_tail_overlap.py', 'gt_rating_qualification.py', 'current_watch_rule.py',
            'dl_replacement.py', 'dl_double_break_recovery.py', 'dl_recover_balance.py'])
        self.assertEqual(calls[2][1], (str(cfg.patch_path('rating_wire')), runtime))
        self.assertEqual(calls[-1][1][2:4], (config.NATIVE_SHA, str(Path(dl.__file__).resolve())))
        self.assertEqual(base_main.__globals__['MANIFEST'], cfg.manifest_path)
        for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
            self.assertEqual(os.environ[name], '1')



class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.allowed = self.root / 'web/config.py'
        self.allowed.parent.mkdir()
        self.allowed.write_text('original')
        self.other = self.root / 'other.py'
        self.other.write_text('other')
        self.adapter = self.root / 'adapter.py'
        self.adapter.write_text('adapter')
        self.release = self.root / 'release.json'
        self.release.write_text(json.dumps({'files': {str(p): manifest.file_sha256(p) for p in (self.allowed,self.other)}}))
        self.cfg = config.RatingEngineConfig(repo_root=self.root, coord_root=self.root,
                packages_dir=self.root/'packages', manifest_path=self.release)
        for target, value in [('BASE_RELEASE', manifest.file_sha256(self.release)),
                ('FROZEN_JSON_SPECS', ()), ('PATCH_SPECS', (config.PatchSpec('adapter','adapter.py', manifest.file_sha256(self.adapter),'bad adapter','python'),))]:
            context = patch.object(manifest, target, value)
            context.start()
            self.addCleanup(context.stop)

    def test_clean_and_allowlisted_drift(self):
        self.assertEqual(manifest.verify_manifest(self.cfg)['checked_count'], 2)
        self.allowed.write_text('changed')
        info = manifest.verify_manifest(self.cfg, strict=False)
        self.assertEqual(info['allowed_drift'], [str(self.allowed)])
        with self.assertRaises(ValueError):
            manifest.verify_manifest(self.cfg, strict=True)
        audit = manifest.audit_bundle(self.cfg)
        self.assertEqual(audit['ok_count'], 1)
        self.assertEqual(audit['allowed_drift'], [str(self.allowed)])
        self.assertEqual(audit['extensions']['.py']['count'], 2)
        self.assertFalse(audit['packages_dir']['exists'])

    def test_bad_hash_and_missing(self):
        self.other.write_text('changed')
        with self.assertRaises(ValueError): manifest.verify_manifest(self.cfg, strict=False)
        self.assertEqual(manifest.audit_bundle(self.cfg)['unexpected_mismatch'], [str(self.other)])
        self.other.unlink()
        with self.assertRaises(ValueError): manifest.verify_manifest(self.cfg)
        self.assertEqual(manifest.audit_bundle(self.cfg)['missing'], [str(self.other)])
        self.allowed.unlink()
        with self.assertRaises(ValueError): manifest.verify_manifest(self.cfg, strict=False)

    def test_bad_release_and_patch(self):
        self.adapter.write_text('changed')
        with self.assertRaisesRegex(ValueError, 'bad adapter'): manifest.verify_manifest(self.cfg)
        self.assertEqual(manifest.audit_bundle(self.cfg)['patch_checks'][0]['status'], 'mismatch')
        self.adapter.unlink()
        self.assertEqual(manifest.audit_bundle(self.cfg)['patch_checks'][0]['status'], 'missing')
        self.release.write_text('{}')
        with self.assertRaises(ValueError): manifest.audit_bundle(self.cfg)

    def test_audit_cli(self):
        output = io.StringIO()
        with redirect_stdout(output): code = sync.main(['--audit','--json'], config=self.cfg)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())['ok_count'], 2)
        self.other.unlink()
        with redirect_stdout(io.StringIO()): self.assertEqual(sync.main(['--json'], config=self.cfg), 1)

    def test_mirror_refuses_repo_and_preserves_sources(self):
        with self.assertRaises(ValueError): sync.mirror_bundle(self.cfg, self.root/'tracked')
        # Use a separate repo so these fixture files are external bundle inputs.
        cfg = replace(self.cfg, repo_root=self.root/'repo')
        with patch.object(sync, 'FROZEN_JSON_SPECS', ()), patch.object(sync, 'PATCH_SPECS', ()):
            destination = cfg.repo_root/'data/rating_bundle'
            result = sync.mirror_bundle(cfg, destination)
            self.assertEqual(len(result['files']), 3)
            self.assertTrue((destination/'mirror_manifest.json').is_file())
            for entry in result['files']:
                self.assertEqual(manifest.file_sha256(destination/entry['path']), entry['sha256'])


class RepositorySealTests(unittest.TestCase):
    def test_deterministic_seal_and_strict_verification(self):
        from hashlib import sha256
        from core.rating_engine import seal
        from scripts.seal_rating_bundle import atomic_write

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            # Exercise the same repository shape and relative paths at a different root.
            shutil.copytree(ROOT / seal.ENGINE, root / seal.ENGINE,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            sources = seal.source_index(ROOT)
            for name in {*seal.EXTRA_FILES, seal.LOCK,
                         *(key.removeprefix('repo/') for key in sources if key.startswith('repo/')),
                         *(p.relative_to(ROOT).as_posix() for p in (ROOT / 'web/services').glob('gt_rating_basis*.py'))}:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            document = seal.generate_manifest(root)
            canonical = seal.canonical(document)
            self.assertEqual(canonical, (ROOT / seal.MANIFEST).read_bytes())

            def write(document):
                data = seal.canonical(document)
                atomic_write(root / seal.MANIFEST, data)
                atomic_write(root / seal.ACTIVE, seal.canonical(
                    {'manifest': seal.MANIFEST, 'release_sha': sha256(data).hexdigest()}))

            write(document)
            self.assertTrue(seal.audit(root)[0]['ok'])
            source_index = root / seal.SOURCE_INDEX
            source = source_index.read_bytes()
            source_index.unlink()
            with self.assertRaisesRegex(ValueError, 'Missing vendor source index'):
                seal.audit(root)
            source_index.write_bytes(source + b' ')
            with self.assertRaisesRegex(ValueError, 'source index digest differs'):
                seal.audit(root)
            source_index.write_bytes(source)
            files = {name: digest for name, digest in document['files'].items() if name != seal.SOURCE_INDEX}
            write({**document, 'files': files})
            with self.assertRaisesRegex(ValueError, 'absent from release manifest'):
                seal.audit(root)
            write(document)
            vendor_cache = root / seal.VENDOR / '__pycache__'
            vendor_cache.mkdir()
            stray = root / seal.VENDOR / 'orphan.pyc'
            stray.touch()
            self.assertEqual(seal.audit(root)[0]['bytecode_artifacts'],
                             [str(vendor_cache.relative_to(root)), str(stray.relative_to(root))])
            self.assertFalse(seal.audit(root)[0]['ok'])
            vendor_cache.rmdir()
            stray.unlink()
            outside = root / 'web/services/gt_rating_display.pyc'
            outside.touch()
            self.assertTrue(seal.audit(root)[0]['ok'])
            self.assertEqual(seal.audit(root, strict_no_pyc=True)[0]['bytecode_artifacts'],
                             ['web/services/gt_rating_display.pyc'])
            self.assertFalse(seal.audit(root, strict_no_pyc=True)[0]['ok'])
            with (root / seal.MANIFEST).open('ab') as stream:
                stream.write(b' ')
            with self.assertRaisesRegex(ValueError, 'digest differs'):
                seal.audit(root)
            for path in ('/absolute/file', '../escape', '.'):
                invalid = {**document, 'files': {**document['files'], path: '0'*64}}
                write(invalid)
                with self.assertRaises(ValueError):
                    seal.audit(root)
            write(document)
            lock = root / seal.LOCK
            lock.write_bytes(b'changed')
            self.assertEqual(seal.audit(root)[0]['unexpected_mismatch'], [seal.LOCK])
            lock.unlink()
            self.assertEqual(seal.audit(root)[0]['missing'], [seal.LOCK])
            lock.symlink_to(ROOT / seal.LOCK)
            with self.assertRaisesRegex(ValueError, 'escapes repository'):
                seal.audit(root)


class ParallelTests(unittest.TestCase):
    def test_balanced_chunks_and_order(self):
        seen = []
        def batch(worker, chunk, allow):
            seen.append([v['dataset'] for v in chunk])
            return {'receipt':[v['dataset'] for v in chunk], 'drift':['known']}
        values = [{'dataset':i} for i in range(5)]
        with patch.object(parity,'run_worker',side_effect=batch):
            result = parity.replay(Path('worker'), values, workers=2)
        self.assertEqual(sorted(seen), [[0,1,2],[3,4]])
        self.assertEqual([r['receipt'] for r in result], list(range(5)))
        with self.assertRaises(ValueError): parity.replay(Path('worker'),values,workers=5)

    def test_traced_local_entry_reuses_base_main(self):
        # Audit hooks cannot be removed, so exercise the real child in isolation.
        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory) / 'release.json'
            release.write_text('{"files": {}}')
            code = r'''import io, json, os, runpy, sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / 'scripts')]
import trace_gt_rating_closure as trace
from core.rating_engine.manifest import file_sha256
trace.RELEASE = file_sha256(Path(os.environ['ZQ_RATING_MANIFEST']))
starts = 0
def rate(dataset, release):
    return {'dataset': dataset, 'starts': starts}
def base_main():
    pass
def entry_main():
    global starts
    starts += 1
    runpy.run_path('rating_worker.py')
    print(json.dumps(rate(json.loads(sys.stdin.readline()), trace.RELEASE)))
def fake_run(path, *args, **kwargs):
    if Path(path).name == 'rating_worker.py':
        return {'main': base_main, 'rate': rate}
    return {'main': entry_main}
runpy.run_path = fake_run
result = trace.child({'worker': str(trace.ROOT / 'scripts/gt_rating_dn.py'),
    'allow_drift': True, 'trace': False, 'datasets': [{'n': 1}, {'n': 2}]})
print(json.dumps(result))
'''
            env = {**os.environ, 'ZQ_RATING_MANIFEST': str(release)}
            result = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(ROOT)],
                                    text=True, capture_output=True, env=env, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            outcome = json.loads(result.stdout)
            self.assertEqual(outcome['receipt'], [{'dataset': {'n':1}, 'starts':1},
                                                  {'dataset': {'n':2}, 'starts':1}])
            self.assertEqual(outcome['drift'], [])

    def test_direct_runner(self):
        with patch.object(parity.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='{"ok":1}',stderr='')) as run, patch.object(manifest,'audit_bundle',return_value={'allowed_drift':['path']}):
            result = parity.run_direct(Path('worker'), {'dataset':{'period':'1h'}},False)
            self.assertEqual(result, {'receipt':{'ok':1},'drift':[]})
            self.assertEqual(run.call_args.args[0], [sys.executable,'-I','-B','worker'])
            self.assertEqual(run.call_args.kwargs['env']['ZQ_RATING_STRICT_MANIFEST'], '1')
            self.assertEqual(json.loads(run.call_args.kwargs['input']), {'period':'1h'})
            self.assertEqual(parity.run_direct(Path('worker'), {'dataset':{}},True)['drift'], ['nonrating:path'])
        with patch.object(parity,'run_direct',side_effect=lambda w,v,a: {'receipt':v['dataset'],'drift':[]}):
            result = parity.replay(Path('worker'),[{'dataset':i} for i in range(7)],workers=2,direct=True)
        self.assertEqual([r['receipt'] for r in result],list(range(7)))
        args = parity.parser().parse_args(['--workers','2','--direct'])
        self.assertEqual(args.worker, ROOT/'scripts/gt_rating_dn.py')
        self.assertTrue(args.direct)


if __name__ == '__main__':
    unittest.main()
