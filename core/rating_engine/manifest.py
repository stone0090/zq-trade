"""Read-only validation and inventory of the sealed rating bundle."""
import hashlib
import json
from pathlib import Path
from .config import (RatingEngineConfig, RELEASE_SHA, NONRATING_DRIFT_ALLOWLIST,
                     FROZEN_JSON_SPECS, PATCH_SPECS)


def file_sha256(path: Path) -> str:
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _manifest(config):
    if file_sha256(config.manifest_path) != RELEASE_SHA:
        raise ValueError('六维评级发布摘要不一致')
    value = json.loads(config.manifest_path.read_bytes())
    if not isinstance(value.get('files'), dict):
        raise ValueError('六维评级发布文件映射无效')
    return value['files']


def verify_manifest(config: RatingEngineConfig, *, strict: bool | None = None) -> dict:
    files = _manifest(config)
    strict_mode = not config.allow_nonrating_drift if strict is None else strict
    allowlist = {str((config.repo_root / rel).resolve()) for rel in NONRATING_DRIFT_ALLOWLIST}
    allowed_drift = []
    for path_str, expected in files.items():
        path = Path(path_str)
        if not path.is_file():
            raise ValueError('六维评级依赖缺失：' + path_str)
        if file_sha256(path) != expected:
            if not strict_mode and str(path.resolve()) in allowlist:
                allowed_drift.append(str(path.resolve()))
            else:
                raise ValueError('六维评级依赖已变更：' + path_str)
    for spec in (*FROZEN_JSON_SPECS, *PATCH_SPECS):
        path = config.resolve_coord(spec.rel_path)
        if not path.is_file() or file_sha256(path) != spec.expected_sha:
            raise ValueError(spec.error_message)
    return {'release': RELEASE_SHA, 'checked_count': len(files),
            'allowed_drift': sorted(allowed_drift),
            'patch_count': len(FROZEN_JSON_SPECS) + len(PATCH_SPECS)}


def audit_bundle(config: RatingEngineConfig) -> dict:
    files = _manifest(config)
    allowlist = {str((config.repo_root / rel).resolve()) for rel in NONRATING_DRIFT_ALLOWLIST}
    result = {'release': RELEASE_SHA, 'checked_count': len(files), 'ok_count': 0,
              'allowed_drift': [], 'unexpected_mismatch': [], 'missing': [],
              'extensions': {ext: {'count': 0, 'total_bytes': 0} for ext in ('.py', '.json', '.joblib')},
              'patch_checks': []}
    for name, expected in files.items():
        path = Path(name)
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
    for spec in (*FROZEN_JSON_SPECS, *PATCH_SPECS):
        path = config.resolve_coord(spec.rel_path)
        status = 'missing' if not path.is_file() else 'ok' if file_sha256(path) == spec.expected_sha else 'mismatch'
        result['patch_checks'].append({'key': spec.key, 'path': str(path), 'status': status})
    packages = [p for p in config.packages_dir.rglob('*') if p.is_file()] if config.packages_dir.is_dir() else []
    result['packages_dir'] = {'exists': config.packages_dir.is_dir(), 'file_count': len(packages),
                              'total_bytes': sum(p.stat().st_size for p in packages)}
    for name in ('allowed_drift', 'unexpected_mismatch', 'missing'):
        result[name].sort()
    return result
