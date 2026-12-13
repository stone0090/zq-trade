"""Verify frozen native receipts and isolated SQLite rating projections."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from contextlib import closing, redirect_stdout
from dataclasses import dataclass
from hashlib import sha256
from tempfile import NamedTemporaryFile
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
RELEASE = 'e8376b032a7d0ab0f42b98c2c9938b1eab529abcf2e482d7002196b68d82feab'
STAGE = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py')
SPECIAL = ('platform_recovery', 'platform_short_window', 'reentered_parent', 'platform_prelaunch',
           'reselected_platform', 'joint_platform', 'dl_boundary', 'sf_prelaunch_rebounds')
BATCH_COUNTS = {'sqlite': 243, 'blind-dl-entry-v1': 9, 'blind-sf-stages-v1': 18,
                'sf-ready-20261128': 6, 'hourly-review-20261209': 60}
FORBIDDEN = (Path('/Users/stone/Documents/Work'), Path('/Users/stone/.local/share/zq-trade/gt173'))
GOLDEN_SUMMARIES = {
    'library-replay': ('outputs', '156d0750af27394e8b4be73efebc77c733324cae28892c5525854f2597c433e1'),
    'blind-replay': ('files', '19230e972a3087b71cee30f86638525ea3f257ed0bb2558e2ece5ec62706940e'),
}
ADJUDICATED_ID = 'c57a240d-6b6d-4dd1-b005-05580dc4363a'
ADJUDICATION_SOURCE = STAGE.parents[5] / '20261207_DL复核17条-102106/复核凭据.json'
ADJUDICATION_SHA = '4928a9d1df709dded3616924f1d32961f6dc2998b51d61caa28517f9efd52f65'
BASIS_GOLDEN_SHA = '44e2c48afb61d976f8d96cc33688478856125b3d4013ee80549346bd36100d4f'
BOUNDARIES = {'ZTS': False, '688343': False, 'MSTR': False, '600820': True}


def resolve_basis_golden(root=ROOT):
    changes = root / 'openspec/changes'
    active = changes / 'p0-phase3-vendor-reseal/golden_basis.json'
    if active.is_file():
        return active
    archived = sorted(path for path in (changes / 'archive').glob(
        '*-p0-phase3-vendor-reseal/golden_basis.json') if path.is_file())
    # Keep imports usable when the corpus is missing. read_json reports the missing path.
    return archived[-1] if archived else active


BASIS_GOLDEN = resolve_basis_golden()


def connect(database):
    db = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only = ON')
    db.row_factory = sqlite3.Row
    return db


def load_rows(db, release, ids=None, limit=None):
    rows = [dict(row) for row in db.execute(
        'SELECT * FROM gt_current_ratings WHERE release=? ORDER BY stock_id,input_sha', (release,))]
    if ids:
        rows = [row for row in rows if row['stock_id'] in ids]
        missing = set(ids) - {row['stock_id'] for row in rows}
        if missing:
            raise ValueError('IDs absent from requested release: ' + ','.join(sorted(missing)))
    return rows[:limit] if limit is not None else rows


def snapshot(database, row):
    sys.path.insert(0, str(ROOT))
    # read_snapshot opens a mode=ro connection itself; enforce query_only too.
    from unittest.mock import patch
    original = sqlite3.connect
    def readonly(*args, **kwargs):
        db = original(*args, **kwargs)
        db.execute('PRAGMA query_only = ON')
        return db
    from web.services.gt_rule_versions import read_snapshot
    with patch.object(sqlite3, 'connect', readonly):
        value = read_snapshot(Path(database), row['stock_id'])
    if value['sha256'] != row['input_sha']:
        raise ValueError('Frozen input SHA differs: ' + row['stock_id'])
    return value


def differences(expected, actual, prefix=''):
    if isinstance(expected, dict) and isinstance(actual, dict):
        result = []
        for key in sorted(expected.keys() | actual.keys()):
            path = prefix + '.' + key if prefix else key
            if key not in expected or key not in actual:
                result.append({'field': path, 'expected': expected.get(key), 'actual': actual.get(key), 'missing': 'expected' if key not in expected else 'actual'})
            else:
                result.extend(differences(expected[key], actual[key], path))
        return result
    if isinstance(expected, list) and isinstance(actual, list):
        result = []
        for index in range(max(len(expected), len(actual))):
            path = f'{prefix}[{index}]'
            if index >= min(len(expected), len(actual)):
                result.append({'field': path, 'missing': 'expected' if index >= len(expected) else 'actual'})
            else:
                result.extend(differences(expected[index], actual[index], path))
        return result
    if (type(expected) is not type(actual) or expected != actual
            or (type(expected) is float and expected.hex() != actual.hex())):
        return [{'field': prefix, 'expected': expected, 'actual': actual}]
    return []


def compare(expected, actual):
    diffs = differences(expected, actual)
    return {'differences': diffs, 'status': 'different' if diffs else 'equal'}


def run_worker(worker, value, allow_drift=True, trace=False, installation_only=False):
    request = {'worker': str(worker), 'allow_drift': allow_drift, 'trace': trace, 'installation_only': installation_only}
    if isinstance(value, list):
        request['datasets'] = [item['dataset'] for item in value]
    else:
        request['dataset'] = value['dataset']
    result = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts/trace_gt_rating_closure.py'), '--child'],
                            input=json.dumps(request), text=True, stdout=subprocess.PIPE,
                            stderr=None if trace else subprocess.PIPE, timeout=7200 if trace else 1800)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def run_direct(worker, value, allow=True):
    env = os.environ.copy()
    if not allow:
        env['ZQ_RATING_STRICT_MANIFEST'] = '1'
    result = subprocess.run([sys.executable, '-I', '-B', str(worker)],
                            input=json.dumps(value['dataset'], allow_nan=False) + '\n',
                            text=True, capture_output=True, timeout=1200, env=env)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    # Inspect exact paths before returning; never replace dependency hashes.
    from core.rating_engine.config import RatingEngineConfig
    from core.rating_engine.manifest import audit_bundle
    info = audit_bundle(RatingEngineConfig())
    return {'receipt': json.loads(result.stdout),
            'drift': ['nonrating:' + p for p in info['allowed_drift']] if allow else []}


def replay(worker, values, *, allow=True, workers=1, direct=False):
    """Return one outcome per input in original order, including uneven chunks."""
    if not 1 <= workers <= 4:
        raise ValueError('--workers must be between 1 and 4')
    if not values:
        return []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        if direct:
            return list(pool.map(lambda value: run_direct(worker, value, allow), values))
        count = min(workers, len(values))
        quotient, remainder = divmod(len(values), count)
        chunks, start = [], 0
        for index in range(count):
            stop = start + quotient + (index < remainder)
            chunks.append(values[start:stop])
            start = stop
        batches = pool.map(lambda chunk: run_worker(worker, chunk, allow), chunks)
        outcomes = []
        for chunk, batch in zip(chunks, batches):
            if len(batch['receipt']) != len(chunk):
                raise ValueError('Worker batch receipt count differs')
            outcomes.extend({'receipt': receipt, 'drift': batch['drift']} for receipt in batch['receipt'])
        return outcomes


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                             allow_nan=False).encode()).hexdigest()


def unique_json(raw):
    def object_from_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f'Duplicate JSON keys: {key}')
            value[key] = item
        return value

    return json.loads(raw, object_pairs_hook=object_from_pairs)


def read_json(path, expected_sha=None):
    raw = path.read_bytes()
    actual_sha = sha256(raw).hexdigest()
    if expected_sha is not None and actual_sha != expected_sha:
        raise ValueError(f'File SHA mismatch: {path}')
    return unique_json(raw), actual_sha


@dataclass
class Case:
    id: str
    batch: str
    value: dict
    input_path: str
    golden: dict
    golden_path: str
    golden_sha: str
    source_sha: str
    stored: dict | None = None

    @property
    def symbol(self):
        return self.value['dataset']['symbol']

    def identity(self):
        return {'id': self.id, 'batch': self.batch, 'symbol': self.symbol,
                'input_path': self.input_path, 'input_sha': self.value['sha256'],
                'source_sha': self.source_sha, 'cutoff': self.value['dataset']['cutoff'],
                'golden_path': self.golden_path, 'golden_file_sha': self.golden_sha,
                'golden_receipt_sha': digest(self.golden)}


def entry_identity(receipt, value, release):
    from web.services.gt_rating_display import entry

    if receipt['release'] != release:
        raise ValueError(f"Release SHA mismatch: {receipt['release']} != {release}")
    if receipt['input_sha'] != value['sha256'] or digest(value['dataset']) != value['sha256']:
        raise ValueError('Frozen input SHA mismatch')
    entry(value['dataset'], receipt['prediction'])


def compare_native(case, actual, candidate_release):
    entry_identity(case.golden, case.value, RELEASE)
    entry_identity(actual, case.value, candidate_release)
    # Each release was validated independently. Compare every remaining key.
    return compare({**case.golden, 'release': candidate_release}, actual)


def audit_inventory(cases, counts):
    from collections import Counter

    actual_counts = dict(Counter(case.batch for case in cases))
    if actual_counts != counts:
        raise ValueError(f'Inventory counts differ: {actual_counts} != {counts}')
    seen = {key: set() for key in ('id', 'input_path', 'input_sha', 'golden_path',
                                  'golden_file_sha', 'golden_receipt_sha', 'source_sha')}
    identities = []
    for case in cases:
        try:
            identity = case.identity()
            for key, values in seen.items():
                value = identity[key]
                if not value or value in values:
                    raise ValueError(f'Missing or duplicate {key}: {value}')
                if key.endswith('_sha') and (len(value) != 64 or any(c not in '0123456789abcdef' for c in value)):
                    raise ValueError(f'Invalid {key}: {value}')
                values.add(value)
            entry_identity(case.golden, case.value, RELEASE)
            if case.stored:
                row = case.stored
                for key in ('release', 'input_sha', 'source_sha', 'cutoff'):
                    expected = RELEASE if key == 'release' else identity[key]
                    if row[key] != expected:
                        raise ValueError(f'SQLite {key} mismatch: {row[key]} != {expected}')
        except (KeyError, ValueError) as error:
            raise ValueError(f'{case.batch}/{case.id}: {error}') from error
        identities.append(identity)
    return {'total': len(cases), 'batches': actual_counts, 'cases': identities}


def sealed_batch(directory, name):
    signature = sha256()
    for path in sorted(directory.iterdir()):
        if path.name in {'catalog.json', 'exclusion.json'} or path.suffix == '.png':
            signature.update(path.name.encode() + b'\0' + sha256(path.read_bytes()).digest())
    if signature.hexdigest() != (directory / 'seal').read_text().strip():
        raise ValueError(f'Holdout seal differs: {directory}')
    documents = []
    for filename in ('exclusion.json', 'catalog.json'):
        doc, _ = read_json(directory / filename)
        rows = {row['id']: row for row in doc['cases']}
        if doc['sample_usage'] != 'test' or doc['batch_id'] != name or len(rows) != len(doc['cases']):
            raise ValueError(f'Invalid holdout membership: {directory / filename}')
        documents.append(rows)
    return documents


def collect_inventory(db, database, data, golden_root):
    _, release_sha = read_json(golden_root / 'release.json', RELEASE)
    native = {}
    by_input = {}
    for folder, (key, expected_sha) in GOLDEN_SUMMARIES.items():
        summary, _ = read_json(golden_root / folder / 'summary.json', expected_sha)
        files = summary[key]
        if {p.stem for p in (golden_root / folder).glob('*.json')} != set(files) | {'summary'}:
            raise ValueError(f'Native receipt files differ from sealed manifest: {folder}')
        for ident, expected in files.items():
            path = golden_root / folder / (ident + '.json')
            receipt, file_sha = read_json(path, expected)
            item = (receipt, str(path), file_sha)
            if receipt['release'] != release_sha or receipt['input_sha'] in by_input:
                raise ValueError(f'Duplicate frozen input or invalid release: {path}')
            native[(folder, ident)] = by_input[receipt['input_sha']] = item

    cases = []
    for row in load_rows(db, RELEASE):
        ident = row['stock_id']
        value = snapshot(database, row)
        source_sha = (value.get('historical_source') or {}).get('original_frozen_sha256') or value['sha256']
        receipt, path, checksum = native[('library-replay', ident)]
        cases.append(Case(ident, 'sqlite', value, f'{database}#stocks/{ident}',
                          receipt, path, checksum, source_sha, row))

    release_dir = data / 'gt_rating_results' / RELEASE
    for batch in BATCH_COUNTS:
        if batch == 'sqlite':
            continue
        input_path = release_dir / 'presentation-inputs' / (batch + '.json')
        receipt_path = release_dir / (batch + '.json')
        inputs, _ = read_json(input_path)
        receipts, _ = read_json(receipt_path)
        members, cards = sealed_batch(data / 'gt-holdout' / batch, batch)
        if not (members.keys() == cards.keys() == inputs.keys() == receipts.keys()):
            raise ValueError(f'Frozen input, catalog and receipt membership differ: {batch}')
        for ident, value in inputs.items():
            expected = members[ident]['market_sha']
            receipt, path, checksum = by_input[expected]
            checks = differences(receipt, receipts[ident])
            if checks:
                raise ValueError(f'{receipt_path}#{ident}: {checks[0]}')
            if value['sha256'] != expected or any(value['dataset'][k] != cards[ident][k]
                                                  for k in ('symbol', 'market', 'cutoff')):
                raise ValueError(f'Holdout input identity differs: {input_path}#{ident}')
            cases.append(Case(ident, batch, value, f'{input_path}#{ident}',
                              receipt, path, checksum, expected))
    if len(native) != len(cases):
        raise ValueError('Native manifest coverage differs from inventory')
    return cases


def install_path_guard():
    """CPython audit events plus explicit probes for unaudited stat calls."""
    from importlib import _bootstrap_external
    from functools import lru_cache, wraps
    from urllib.parse import unquote, urlsplit

    violations = []
    def path_key(path):
        return path.casefold() if sys.platform == 'darwin' else path

    roots = {path_key(name) for root in FORBIDDEN for name in (os.path.abspath(root), os.path.realpath(root))}
    resolving = False
    realpath = lru_cache(maxsize=16384)(os.path.realpath)

    def under_forbidden_root(path):
        key = path_key(path)
        return any(key == root or key.startswith(root + os.sep) for root in roots)

    def check(event, path):
        nonlocal resolving
        if resolving or not isinstance(path, (str, bytes, os.PathLike)):
            return
        name = os.fsdecode(path)
        if event == 'sqlite3.connect' and name.startswith('file:'):
            name = unquote(urlsplit(name).path)
        if not os.path.isabs(name):
            name = os.path.join(os.getcwd(), name)
        forbidden = under_forbidden_root(os.path.normpath(name))
        if not forbidden:
            resolving = True
            try:
                forbidden = under_forbidden_root(realpath(name))
            finally:
                resolving = False
        if forbidden:
            violations.append({'event': event, 'path': name})
            raise PermissionError(f'Forbidden external path ({event}): {name}')

    def audit(event, args):
        if event in {'open', 'os.listdir', 'os.scandir', 'os.chdir', 'os.readlink', 'sqlite3.connect',
                     'os.stat', 'os.lstat', 'os.access', 'ctypes.dlopen', 'os.remove', 'os.rmdir',
                     'os.mkdir', 'os.chmod', 'os.chown', 'os.utime', 'os.truncate', 'os.setxattr',
                     'os.removexattr', 'os.getxattr', 'os.listxattr'}:
            check(event, args[0])
        elif event in {'os.rename', 'os.link', 'os.symlink'}:
            for path in args[:2]:
                check(event, path)
        elif event == 'import':
            check(event, args[1])
        elif event == 'exec':
            check(event, args[0].co_filename)
        elif event in {'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn'}:
            raise PermissionError(f'Candidate must stay in audited process: {event}')

    def probe(operation, original):
        @wraps(original)
        def checked(path, *args, **kwargs):
            dir_fd = kwargs.get('dir_fd')
            if (dir_fd is not None and isinstance(path, (str, bytes, os.PathLike))
                    and not os.path.isabs(path)):
                raise PermissionError(f'Relative dir_fd probe cannot be audited: {operation}')
            sys.audit(operation, path)
            return original(path, *args, **kwargs)
        return checked

    sys.addaudithook(audit)
    os.stat = probe('os.stat', os.stat)
    os.lstat = probe('os.lstat', os.lstat)
    os.access = probe('os.access', os.access)
    # importlib binds the platform stat function directly.
    _bootstrap_external._path_stat = probe('os.stat', _bootstrap_external._path_stat)
    return violations


def candidate_child():
    request = json.load(sys.stdin)
    violations = install_path_guard() if request['forbid'] else []
    output = sys.stdout
    try:
        with redirect_stdout(sys.stderr):
            from core.rating_engine.config import RatingEngineConfig, RELEASE_SHA
            from core.rating_engine.manifest import file_sha256, verify_manifest
            from core.rating_engine import pipeline
            from web.services import gt_rating_basis_worker as basis
            from core.rating_engine.observation import observe_rating

            config = RatingEngineConfig.vendored()
            manifest_sha = file_sha256(config.manifest_path)
            verified = verify_manifest(config, strict=True)
            runtime = pipeline.build_runtime(config, verify=False)
            results = {}
            for ident, market, detail in request['cases']:
                try:
                    if detail:
                        with observe_rating(market_candidate=True) as observer:
                            receipt = pipeline.evaluate_market(market, runtime=runtime)
                            observed = {}
                            basis.collect(observed, receipt['prediction'], observer.matching(receipt['prediction']))
                            results[ident] = basis.display(receipt, observed)
                    else:
                        results[ident] = {'receipt': pipeline.evaluate_market(market, runtime=runtime)}
                except Exception as error:
                    results[ident] = {'error': str(error)}
                if violations:
                    break
            report = {'results': results, 'release': RELEASE_SHA,
                      'manifest_sha': manifest_sha, 'verified': verified}
    except Exception as error:
        report = {'error': str(error)}
    json.dump({**report, 'external_accesses': violations}, output, ensure_ascii=False, allow_nan=False)


def candidate_replay(cases, detail_ids, *, forbid, workers, direct=False):
    def run(chunk):
        request = {'forbid': forbid, 'cases': [(c.id, c.value['dataset'], c.id in detail_ids) for c in chunk]}
        with NamedTemporaryFile(mode='w+b') as log:
            result = subprocess.run([sys.executable, '-I', '-B', __file__, '--candidate-child'],
                                    input=json.dumps(request, allow_nan=False), text=True,
                                    stdout=subprocess.PIPE, stderr=log, timeout=14400)
            if result.returncode:
                log.seek(0, os.SEEK_END)
                log.seek(max(0, log.tell() - 4000))
                raise RuntimeError(log.read().decode(errors='replace'))
        reply = json.loads(result.stdout)
        if reply.get('results', {}).keys() - {c.id for c in chunk}:
            raise ValueError('Candidate returned unexpected sample IDs')
        return reply

    count = min(workers, len(cases))
    # Distribute long inputs and regions across workers, alongside shorter ones.
    ordered = sorted(cases, key=lambda case: (len(case.value['dataset']['bars']), case.id), reverse=True)
    chunks = ([case] for case in ordered) if direct else (ordered[i::count] for i in range(count))
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(run, chunk) for chunk in chunks]
        for future in as_completed(futures):
            yield future.result()


def approved_reply(case, receipt, approval):
    from web.services.gt_rating_display import entry

    if case.id != ADJUDICATED_ID or case.symbol != '601995':
        raise ValueError('No projection override defined for this case')
    original = receipt['prediction']
    native_grades = dict(dl='S', pt='B', lk='B', sf='1st', ty='C', dn='不适用')
    binding = {'id': case.id, 'symbol': '601995', 'input_sha': case.value['sha256'],
               'entry_sha': original['entry_sha'], 'entry': 237, 'direction': 'short',
               'time': entry(case.value['dataset'], original)['time'],
               'library': 'gt', 'window': [165, 234], 'bars': 70, 'grade': 'C'}
    if differences(binding, {key: approval[key] for key in binding}) or not approval['note']:
        raise ValueError('601995 adjudication evidence does not bind to the frozen entry')
    if original['bar'] != 236 or original['direction'] != 'short' or differences(native_grades, original['grades']):
        raise ValueError('601995 native K237 short grades differ')
    adjudication = {'input_sha': binding['input_sha'], 'entry_sha': binding['entry_sha'],
                    'span': [164, 233], 'source': str(ADJUDICATION_SOURCE), 'reason': approval['note']}
    identity = {key: original[key] for key in ('bar', 'direction', 'entry_sha')}
    grades = {key: 'C' if key == 'dl' else '不适用' for key in native_grades}
    override = {'release': receipt['release'], 'input_sha': binding['input_sha'],
                'prediction': {**identity, 'grades': grades, 'group': '近两周没机会'},
                'sf_observation': {**identity, 'sf': '不适用'},
                'ty_observation': {**identity, 'ty': '不适用', 'span': None, 'launch': None},
                'ty_reason': None, 'dn_reason': None, 'adjudication': adjudication}
    rerated = approval['rerated']
    for field in ('input_sha', 'prediction', 'sf_observation', 'ty_observation', 'ty_reason', 'dn_reason'):
        if differences(rerated[field], override[field]):
            raise ValueError(f'601995 adjudication replay differs: {field}')
    return override


def isolated_library(source, target):
    # The view and its input rows flow through SQLite on both sides.
    columns = ('id', 'symbol', 'symbol_name', 'market', 'end_date', 'status',
               'created_at', 'updated_at', 'analyzed_at', 'kline_end_time',
               'is_gt_sample', 'sample_purpose', 'score_card_json')
    target.row_factory = sqlite3.Row
    target.execute(f"CREATE TABLE stocks (id TEXT PRIMARY KEY, {', '.join(columns[1:])})")
    target.executemany(f"INSERT INTO stocks VALUES ({','.join('?' for _ in columns)})",
                       source.execute(f"SELECT {', '.join(columns)} FROM stocks WHERE is_gt_sample=1"))
    target.execute('CREATE TABLE gt_analysis_inputs(stock_id, cutoff, original_sha256, evidence_json)')
    target.executemany('INSERT INTO gt_analysis_inputs VALUES (?,?,?,?)', source.execute(
        '''SELECT p.stock_id, p.cutoff, p.original_sha256, p.evidence_json
           FROM gt_analysis_inputs p JOIN stocks s ON s.id=p.stock_id WHERE s.is_gt_sample=1'''))
    sql = source.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name='gt_current_ratings'").fetchone()[0]
    target.execute(sql)
    # The isolated target starts with no binding and receives only candidate projections.
    from web.services.gt_rating import install
    install(target)


def library_row(db, ident):
    row, = db.execute('SELECT * FROM gt_rating_library WHERE id=?', (ident,)).fetchall()
    value = dict(row)
    value['score_card_json'] = unique_json(value['score_card_json'])
    return value


def project_case(case, receipt, approval, expected_view, target):
    from web.services.gt_rating import RELEASE_SHA, record
    from web.services.gt_rating_basis import _SPECIAL_BASIS_SPECS, _special_basis

    expected = unique_json(case.stored['result_json'])
    if case.id == ADJUDICATED_ID:
        reply = approved_reply(case, receipt, approval)
    else:
        if 'adjudication' in expected or 'adjudication' in receipt:
            raise ValueError('Unexpected adjudication')
        reply = receipt
    record(None, case.id, case.value, reply, connection=target)
    stored, = target.execute('SELECT * FROM gt_current_ratings WHERE stock_id=?', (case.id,)).fetchall()
    actual = unique_json(stored['result_json'])
    checks = differences({**case.stored, 'release': RELEASE_SHA,
                           'result_json': {**expected, 'release': RELEASE_SHA}},
                          {**dict(stored), 'result_json': actual}, 'storage')
    checks.extend(differences(expected_view, library_row(target, case.id), 'library'))
    special = None
    for spec in _SPECIAL_BASIS_SPECS:
        key = spec[0]
        if key in expected and key in actual:
            lhs = _special_basis(spec, case.value, expected['prediction'], expected[key], expected)
            rhs = _special_basis(spec, case.value, actual['prediction'], actual[key], actual)
            checks.extend(differences(lhs, rhs, f'display.{key}'))
            if key in ('dl_boundary', 'adjudication'):
                special = rhs
    evidence = {}
    if case.symbol in BOUNDARIES:
        admitted = BOUNDARIES[case.symbol]
        checks.extend(differences(
            {'native_present': True, 'previous_balance': admitted, 'stored_present': admitted},
            {'native_present': 'dl_boundary' in receipt,
             'previous_balance': bool(receipt.get('dl_boundary', {}).get('previous_balance')),
             'stored_present': 'dl_boundary' in actual}, 'required_dl_boundary'))
        evidence = {'native_dl_boundary': receipt.get('dl_boundary'), 'stored_dl_boundary': 'dl_boundary' in actual,
                    'basis': special}
    if case.id == ADJUDICATED_ID:
        evidence = {'native_prediction': receipt['prediction'], 'stored_prediction': actual['prediction'],
                    'adjudication': actual['adjudication'], 'sf_observation': actual['sf_observation'],
                    'ty_observation': actual['ty_observation'], 'basis': special}
    return {'differences': checks, 'status': 'different' if checks else 'equal', **evidence}


def detail_cases(cases):
    corpus, _ = read_json(BASIS_GOLDEN, BASIS_GOLDEN_SHA)
    if not corpus:
        raise ValueError('No golden detail samples')
    result = {}
    for case in cases:
        if case.id in corpus:
            reference = corpus[case.id]
            if digest(case.golden) != reference['receipt_sha']:
                raise ValueError(f'Detail baseline receipt SHA differs: {case.id}')
            result[case.id] = reference
    return result


def checked(function, *args):
    try:
        return function(*args)
    except (KeyError, TypeError, ValueError, sqlite3.Error) as error:
        return {'status': 'different', 'differences': [{'field': 'validation', 'error': str(error)}]}


def summarize(rows):
    equal = sum(row['status'] == 'equal' for row in rows)
    return {'total': len(rows), 'equal': equal, 'different': len(rows) - equal, 'results': rows}


def verify_all(target, cases, expected_views, args):
    from core.rating_engine.config import RELEASE_SHA

    details = detail_cases(cases) if args.verify_basis or args.all else {}
    if args.all and not {'ZTS', '600820', '601995'} <= {c.symbol for c in cases if c.id in details}:
        raise ValueError('Required native detail baseline samples are missing')
    approval = None
    if any(case.id == ADJUDICATED_ID for case in cases):
        approvals, _ = read_json(ADJUDICATION_SOURCE, ADJUDICATION_SHA)
        approval, = (item for item in approvals if item['id'] == ADJUDICATED_ID)
    batches = candidate_replay(cases, details, forbid=args.forbid_external_paths, workers=args.workers,
                               direct=args.direct)
    native, projected, basis = [], [], []
    errors, accesses, outcomes = [], [], {}
    for batch in batches:
        accesses.extend(batch['external_accesses'])
        if 'error' in batch:
            errors.append(batch['error'])
            continue
        if (batch['release'] != RELEASE_SHA or batch['manifest_sha'] != RELEASE_SHA
                or batch['verified']['allowed_drift'] or batch['verified']['release'] != RELEASE_SHA):
            errors.append('Candidate manifest identity differs')
            continue
        if outcomes.keys() & batch['results'].keys():
            errors.append('Duplicate candidate results')
        outcomes.update(batch['results'])
        print(f'Candidate receipts returned for {len(outcomes)}/{len(cases)} inputs', file=sys.stderr, flush=True)
    for case in cases:
        ident = {'id': case.id, 'symbol': case.symbol, 'batch': case.batch}
        outcome = outcomes.get(case.id, {})
        if 'receipt' not in outcome:
            failure = {'status': 'different', 'differences': [
                {'field': 'receipt', 'error': outcome.get('error', 'Candidate receipt missing')}]}
            native.append({**ident, **failure})
            if case.stored:
                projected.append({**ident, **failure})
            if case.id in details:
                basis.append({**ident, **failure})
            continue
        receipt = outcome['receipt']
        native.append({**ident, 'candidate_receipt_sha': digest(receipt),
                       **checked(compare_native, case, receipt, RELEASE_SHA)})
        if case.stored:
            projected.append({**ident, **checked(project_case, case, receipt, approval,
                                                 expected_views[case.id], target)})
        if case.id in details:
            detail = {key: value for key, value in outcome.items() if key != 'receipt'}
            reference = details[case.id]
            basis.append({**ident, 'source': reference['source'], 'source_sha': reference['source_sha'],
                          'actual': detail, **compare(reference['detail'], detail)})
    return {'baseline_release': RELEASE, 'candidate_receipt_release': RELEASE_SHA,
            'candidate_manifest_sha': RELEASE_SHA,
            'layer1': summarize(native), 'layer2': summarize(projected), 'basis': summarize(basis),
            'external_path_guard': args.forbid_external_paths, 'external_path_access_count': len(accesses),
            'external_path_accesses': accesses, 'worker_errors': errors}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers', type=int, choices=range(1, 17), default=min(12, os.cpu_count() or 1))
    p.add_argument('--direct', action='store_true', help='start a new audited worker for each case')
    p.add_argument('--worker', type=Path, default=ROOT / 'scripts/gt_rating_dn.py')
    p.add_argument('--release', default=RELEASE)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--limit', type=int)
    group.add_argument('--ids')
    group.add_argument('--all', action='store_true')
    p.add_argument('--inventory', action='store_true')
    p.add_argument('--forbid-external-paths', action='store_true')
    p.add_argument('--verify-basis', action='store_true')
    p.add_argument('--json', action='store_true')
    p.add_argument('--output', type=Path)
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        p.error('--limit must be positive')
    if args.worker.resolve() != ROOT / 'scripts/gt_rating_dn.py' or args.release != RELEASE:
        p.error('This inventory binds the vendored DN worker and the e8376b032a7d baseline')
    database = ROOT / 'data/zqtrade.db'
    data = database.parent
    if args.output:
        args.output = args.output.resolve()
        restricted = (*FORBIDDEN, data)
        if args.output == BASIS_GOLDEN or any(args.output.is_relative_to(path) for path in restricted):
            p.error('--output must be outside protected evidence paths')
    status, report = 1, {}
    try:
        with closing(sqlite3.connect(':memory:')) as target:
            with closing(connect(database)) as db:
                db.execute('BEGIN')
                cases = collect_inventory(db, database, data, STAGE.parents[2])
                report['inventory'] = audit_inventory(cases, BATCH_COUNTS)
                if not args.inventory:
                    isolated_library(db, target)
                    expected_views = {case.id: library_row(db, case.id) for case in cases if case.stored}
            if not args.inventory:
                if args.ids:
                    ids = set(args.ids.split(','))
                    cases = [case for case in cases if case.id in ids]
                    if ids != {case.id for case in cases}:
                        raise ValueError('Unknown inventory IDs: ' + ','.join(sorted(ids - {case.id for case in cases})))
                report.update(verify_all(target, cases[:args.limit], expected_views, args))
            status = int(bool(report.get('external_path_access_count') or report.get('worker_errors')
                              or any(report.get(key, {}).get('different') for key in ('layer1', 'layer2', 'basis'))))
    except (KeyError, OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        report['error'] = str(error)
    report['exit_code'] = status
    rendered = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    if args.output:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=args.output.parent, delete=False) as stream:
            stream.write(rendered + '\n')
        Path(stream.name).replace(args.output)
    if args.json:
        print(rendered)
    else:
        print(report.get('error') or ' | '.join(
            f'{key} {report[key].get("equal", report[key]["total"])}/{report[key]["total"]}'
            for key in ('inventory', 'layer1', 'layer2', 'basis') if key in report))
        for error in report.get('worker_errors', ()):
            print(error, file=sys.stderr)
        for access in report.get('external_path_accesses', ()):
            print(f"Forbidden external path ({access['event']}): {access['path']}", file=sys.stderr)
    return status


if __name__ == '__main__':
    if sys.argv[1:] == ['--candidate-child']:
        candidate_child()
    else:
        sys.exit(main())
