"""Read-only validation and inventory of the sealed rating bundle."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from .config import (RatingEngineConfig, BASE_RELEASE, RELEASE_SHA, NONRATING_DRIFT_ALLOWLIST,
                     FROZEN_JSON_SPECS, PATCH_SPECS, VENDOR_MANIFEST_PATH)
from . import seal
from .seal import file_sha256
from .paths import REPO_ROOT, VENDOR_WORK_ROOT, resolve_vendor_path

# Read-only provenance for relocated historical sources.
VENDOR_MANIFEST_SHA = seal.SOURCE_INDEX_SHA


def _is_repository_manifest(config):
    return config.manifest_path == config.repo_root / seal.MANIFEST


def _manifest(config):
    raw = config.manifest_path.read_bytes()
    value = json.loads(raw)
    expected = VENDOR_MANIFEST_SHA if _is_vendor_manifest(config) else BASE_RELEASE
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('六维评级发布摘要不一致')
    if not isinstance(value.get('files'), dict):
        raise ValueError('六维评级发布文件映射无效')
    return value['files']


def _is_vendor_manifest(config):
    return config.manifest_path.resolve() == VENDOR_MANIFEST_PATH


def manifest_files(config):
    if _is_repository_manifest(config):
        result, files = seal.audit(config.repo_root)
        if not result['ok']:
            raise ValueError(f'Repository rating bundle verification failed: {result}')
        return files
    files = _manifest(config)
    if not _is_vendor_manifest(config):
        return {Path(path): digest for path, digest in files.items()}

    resolved = {}
    repo = config.repo_root.resolve()
    for name, metadata in files.items():
        scope, relative = name.split('/', 1)
        if scope == 'work':
            path = resolve_vendor_path(relative)
        elif scope == 'repo':
            path = (repo / relative).resolve()
            if Path(relative).is_absolute() or not path.is_relative_to(repo):
                raise ValueError('六维评级依赖路径越界：' + name)
        else:
            raise ValueError('六维评级依赖范围无效：' + name)
        if path in resolved:
            raise ValueError('六维评级依赖重复：' + name)
        resolved[path] = metadata['sha256']
    return resolved


def matches_source_sha(path, expected):
    """Bind a historical digest to its verified relocated source."""
    path = Path(path).resolve()
    if not path.is_relative_to(VENDOR_WORK_ROOT):
        return False
    record = _vendor_sources().get('work/' + path.relative_to(VENDOR_WORK_ROOT).as_posix())
    return bool(record and record['source_sha256'] == expected and file_sha256(path) == record['sha256'])


@lru_cache(maxsize=1)
def _vendor_sources():
    return seal.source_index(REPO_ROOT)


def source_json_digest(path):
    """Return the canonical digest bound to a frozen model before relocation."""
    path = Path(path).resolve()
    if not path.is_relative_to(VENDOR_WORK_ROOT):
        return None
    record = _vendor_sources()['work/' + path.relative_to(VENDOR_WORK_ROOT).as_posix()]
    if file_sha256(path) != record['sha256']:
        raise ValueError('评级模型配置摘要不一致：' + path.name)
    return record.get('source_json_sha256')


def read_nested_release(path):
    """Read runtime metadata already covered by the verified local manifest."""
    path = Path(path).resolve()
    if not path.is_relative_to(VENDOR_WORK_ROOT):
        raise ValueError('六维评级封存路径越界：' + str(path))
    record = _vendor_sources().get('work/' + path.relative_to(VENDOR_WORK_ROOT).as_posix())
    if record is None:
        raise ValueError('六维评级封存未列入本地清单：' + path.name)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != record['sha256']:
        raise ValueError('六维评级封存摘要不一致：' + path.name)
    value = json.loads(raw)
    if 'market_runtime' in value:
        value['market_runtime'] = str(resolve_vendor_path(value['market_runtime']))
    if 'banks' in value:
        value['banks'] = {key: {name: resolve_vendor_path(relative) for name, relative in models.items()}
                          for key, models in value['banks'].items()}
    if 'files' in value:
        value['files'] = frozenset(resolve_vendor_path(relative) for relative in value['files'])
    return value


def verify_manifest(config: RatingEngineConfig, *, strict: bool | None = None) -> dict:
    files = manifest_files(config)
    if _is_repository_manifest(config):
        entries = (config.worker_path, *(config.resolve_coord(s.rel_path) for s in PATCH_SPECS))
        if config.packages_dir is not None or any(path.resolve() not in files for path in entries):
            raise ValueError('Rating runtime inputs are outside the sealed inventory')
        return {'release': seal.read_active(config.repo_root.resolve()), 'checked_count': len(files),
                'allowed_drift': [], 'patch_count': 0}
    vendored = _is_vendor_manifest(config)
    if vendored:
        _vendor_sources()
        entries = (config.worker_path, *(config.resolve_coord(s.rel_path) for s in PATCH_SPECS))
        if any(path.resolve() not in files for path in entries):
            raise ValueError('六维评级接线入口未列入本地清单')
    strict_mode = not config.allow_nonrating_drift if strict is None else strict
    allowlist = {str((config.repo_root / rel).resolve()) for rel in NONRATING_DRIFT_ALLOWLIST}
    allowed_drift = []
    for path, expected in files.items():
        path_str = str(path)
        if not path.is_file():
            raise ValueError('六维评级依赖缺失：' + path_str)
        if file_sha256(path) != expected:
            if not strict_mode and str(path.resolve()) in allowlist:
                allowed_drift.append(str(path.resolve()))
            else:
                raise ValueError('六维评级依赖已变更：' + path_str)
    specs = () if vendored else (*FROZEN_JSON_SPECS, *PATCH_SPECS)
    for spec in specs:
        path = config.resolve_coord(spec.rel_path)
        if not path.is_file() or file_sha256(path) != spec.expected_sha:
            raise ValueError(spec.error_message)
    return {'release': BASE_RELEASE, 'checked_count': len(files),
            'allowed_drift': sorted(allowed_drift),
            'patch_count': len(specs)}


def audit_bundle(config: RatingEngineConfig) -> dict:
    if _is_repository_manifest(config):
        return seal.audit(config.repo_root)[0]
    files = manifest_files(config)
    allowlist = {str((config.repo_root / rel).resolve()) for rel in NONRATING_DRIFT_ALLOWLIST}
    result = {'release': BASE_RELEASE, 'checked_count': len(files), 'ok_count': 0,
              'allowed_drift': [], 'unexpected_mismatch': [], 'missing': [],
              'extensions': {ext: {'count': 0, 'total_bytes': 0} for ext in ('.py', '.json', '.joblib')},
              'patch_checks': []}
    for path, expected in files.items():
        name = str(path)
        if not path.is_file():
            result['missing'].append(name)
            continue
        if path.suffix in result['extensions']:
            stats = result['extensions'][path.suffix]
            stats['count'] += 1
            stats['total_bytes'] += path.stat().st_size
        if file_sha256(path) == expected:
            result['ok_count'] += 1
        else:
            result['allowed_drift' if str(path.resolve()) in allowlist else 'unexpected_mismatch'].append(name)
    specs = () if _is_vendor_manifest(config) else (*FROZEN_JSON_SPECS, *PATCH_SPECS)
    for spec in specs:
        path = config.resolve_coord(spec.rel_path)
        status = 'missing' if not path.is_file() else 'ok' if file_sha256(path) == spec.expected_sha else 'mismatch'
        result['patch_checks'].append({'key': spec.key, 'path': str(path), 'status': status})
    packages_exist = config.packages_dir is not None and config.packages_dir.is_dir()
    packages = [p for p in config.packages_dir.rglob('*') if p.is_file()] if packages_exist else []
    result['packages_dir'] = {'exists': packages_exist, 'file_count': len(packages),
                              'total_bytes': sum(p.stat().st_size for p in packages)}
    for name in ('allowed_drift', 'unexpected_mismatch', 'missing'):
        result[name].sort()
    return result
