"""Canonical repository-relative rating release inventory and verification."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

from .legacy_releases import RELEASES, RELEASE_SHA as BASE_RELEASE

ENGINE = Path('core/rating_engine')
MANIFEST = (ENGINE / 'release_manifest.json').as_posix()
ACTIVE = (ENGINE / 'active_release.json').as_posix()
VENDOR = ENGINE / 'vendor'
SOURCE_INDEX = (VENDOR / 'runtime_manifest.json').as_posix()
SOURCE_INDEX_SHA = 'e42fa5b81fbf0b7130702ec8b4139d060083dad027e081d6b3f19db0f97852f3'
LOCK = 'requirements.lock.txt'
ENTRYPOINTS = {
    'rating': 'scripts/gt_rating_dn.py',
    'detail': 'web/services/gt_rating_basis_worker.py',
    'worker': (VENDOR / 'work' / RELEASES[BASE_RELEASE].entry).as_posix(),
}
EXTRA_FILES = {
    *ENTRYPOINTS.values(), 'core/opportunity_horizon.py', 'core/entry_timing.py',
    'web/__init__.py', 'web/services/__init__.py',
    *(f'web/services/{name}.py' for name in
      ('gt_rating_display', 'gt_rating_qualification', 'dl_failed_departure')),
    *(f'core/data/{name}.py' for name in ('market_clock', 'source_receipts', 'quote_digest', 'fetcher')),
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode('utf-8')


def checked_path(root, name):
    relative = Path(name)
    if relative.is_absolute() or '..' in relative.parts or relative.as_posix() != name:
        raise ValueError(f'Invalid bundle path: {name}')
    path = (root / relative).resolve()
    if path == root or not path.is_relative_to(root):
        raise ValueError(f'Bundle path escapes repository: {name}')
    return path


def file_sha256(path):
    with Path(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def source_index(root):
    path = checked_path(root, SOURCE_INDEX)
    if not path.is_file():
        raise ValueError(f'Missing vendor source index: {SOURCE_INDEX}')
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_INDEX_SHA:
        raise ValueError('Historical vendor source index digest differs')
    files = json.loads(raw)['files']
    if not isinstance(files, dict) or not files:
        raise ValueError('Invalid vendor source index inventory')
    return files


def read_active(root):
    active = json.loads(checked_path(root, ACTIVE).read_bytes())
    checked_path(root, active['manifest'])
    if active['manifest'] != MANIFEST or not re.fullmatch(r'[0-9a-f]{64}', active['release_sha']):
        raise ValueError('Invalid active rating release')
    return active['release_sha']


def inventory(root, sources):
    # Also include the repository-local dependencies recorded by the vendor trace.
    files = EXTRA_FILES | {key.removeprefix('repo/') for key in sources if key.startswith('repo/')}
    files.update(p.relative_to(root).as_posix()
                 for p in (root / 'web/services').glob('gt_rating_basis*.py'))
    for directory, subdirs, names in checked_path(root, ENGINE.as_posix()).walk(follow_symlinks=False):
        if '__pycache__' in subdirs:
            subdirs.remove('__pycache__')
        for subdir in subdirs:
            checked_path(root, (directory / subdir).relative_to(root).as_posix())
        files.update((directory / name).relative_to(root).as_posix()
                     for name in names if not name.endswith('.pyc'))
    return files - {MANIFEST, ACTIVE, LOCK}


def model_metadata(root, name, sources):
    relative = Path(name).relative_to(VENDOR / 'work').as_posix()
    record = sources['work/' + relative]
    return {'sha256': file_sha256(checked_path(root, name)), 'size': checked_path(root, name).stat().st_size,
            'source': f'legacy_{BASE_RELEASE[:12]}:{relative}',
            'source_sha256': record['source_sha256']}


def generate_manifest(root):
    sources = source_index(root)
    files, models = {}, {}
    for name in inventory(root, sources):
        if name.endswith('.joblib'):
            models[name] = model_metadata(root, name, sources)
        else:
            files[name] = file_sha256(checked_path(root, name))
    return {'schema_version': 1, 'base_release': BASE_RELEASE, 'entrypoints': ENTRYPOINTS,
            'files': files, 'models': models,
            'dependency_lock': {'path': LOCK, 'sha256': file_sha256(checked_path(root, LOCK))}}


def bytecode_artifacts(root, paths, *, strict_no_pyc):
    vendor = checked_path(root, VENDOR.as_posix())
    artifacts = {directory / name
                 for directory, subdirs, files in vendor.walk(follow_symlinks=False)
                 for name in (*subdirs, *files) if name == '__pycache__' or name.endswith('.pyc')}
    if strict_no_pyc:
        # In deployment, also reject orphan caches in sealed source directories.
        directories = {path.parent for path in paths if path.suffix == '.py' and not path.is_relative_to(vendor)}
        for directory in directories:
            if directory.is_dir():
                artifacts.update(path for path in directory.iterdir()
                                 if path.name == '__pycache__' or path.suffix == '.pyc')
    return sorted(path.relative_to(root).as_posix() for path in artifacts)


def audit(root, *, strict_no_pyc=False):
    root = root.resolve()
    release = read_active(root)
    raw = checked_path(root, MANIFEST).read_bytes()
    if sha256(raw).hexdigest() != release:
        raise ValueError('Rating manifest digest differs from active release')
    manifest = json.loads(raw)
    if (raw != canonical(manifest) or manifest['schema_version'] != 1
            or manifest['base_release'] != BASE_RELEASE or manifest['entrypoints'] != ENTRYPOINTS
            or manifest['dependency_lock']['path'] != LOCK):
        raise ValueError('Invalid repository rating manifest')
    files, models = manifest['files'], manifest['models']
    if files.keys() & models.keys() or LOCK in files or LOCK in models:
        raise ValueError('Duplicate rating manifest paths')
    if SOURCE_INDEX not in files:
        raise ValueError(f'Vendor source index is absent from release manifest: {SOURCE_INDEX}')
    paths = {name: checked_path(root, name) for name in (*files, *models, LOCK)}
    if len(set(paths.values())) != len(paths):
        raise ValueError('Rating manifest paths resolve to duplicate files')
    # Check the historical provenance index before using its inventory.
    sources = source_index(root)
    expected = inventory(root, sources)
    unexpected = expected - files.keys() - models.keys()
    missing = []
    verified = {}
    for name, path in paths.items():
        if not path.is_file():
            missing.append(name)
            continue
        if name in models:
            if not name.endswith('.joblib') or model_metadata(root, name, sources) != models[name]:
                unexpected.add(name)
                continue
            digest = models[name]['sha256']
        else:
            digest = manifest['dependency_lock']['sha256'] if name == LOCK else files[name]
            if name.endswith('.joblib') or (name != LOCK and name not in expected) or file_sha256(path) != digest:
                unexpected.add(name)
                continue
        verified[path] = digest
    result = {'release': release, 'checked_count': len(paths), 'ok_count': len(verified),
              'missing': sorted(missing), 'unexpected_mismatch': sorted(unexpected),
              'allowed_drift': [], 'patch_checks': [], 'model_count': len(models),
              'bytecode_artifacts': bytecode_artifacts(root, paths.values(), strict_no_pyc=strict_no_pyc)}
    result['ok'] = not (missing or unexpected or result['bytecode_artifacts'])
    return result, verified
