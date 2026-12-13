"""Audit or copy the verified rating bundle without changing sources."""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core.rating_engine.config import RatingEngineConfig, FROZEN_JSON_SPECS, PATCH_SPECS, VENDOR_MANIFEST_PATH
from core.rating_engine.manifest import audit_bundle, verify_manifest, file_sha256, manifest_files
from core.rating_engine.paths import VENDOR_WORK_ROOT
from core.rating_engine import seal


def mirror_bundle(config, destination):
    destination = Path(destination).resolve()
    repo = config.repo_root.resolve()
    if destination.is_relative_to(repo) and not any(
            destination.is_relative_to(repo / 'data' / folder)
            for folder in ('rating_bundle', 'rating_models')):
        raise ValueError('Mirror destination must be outside repository or in data/rating_bundle or data/rating_models')
    verify_manifest(config)
    files = manifest_files(config)
    repository_seal = config.manifest_path == config.repo_root / seal.MANIFEST
    if repository_seal:
        sources = dict(files)
        active = seal.checked_path(repo, seal.ACTIVE)
        sources[active] = file_sha256(active)
    else:
        sources = {path.resolve(): digest for path, digest in files.items()
                   if path.resolve().is_relative_to(VENDOR_WORK_ROOT)
                   or not path.resolve().is_relative_to(repo)}
        if config.manifest_path.resolve() != VENDOR_MANIFEST_PATH:
            sources.update({config.resolve_coord(s.rel_path).resolve(): s.expected_sha
                            for s in (*FROZEN_JSON_SPECS, *PATCH_SPECS)})
    sources[config.manifest_path.resolve()] = file_sha256(config.manifest_path)
    entries = []
    plan = []
    for source, expected in sorted(sources.items()):
        if repository_seal:
            relative = source.relative_to(repo)
        elif source.is_relative_to(VENDOR_WORK_ROOT):
            relative = Path('work') / source.relative_to(VENDOR_WORK_ROOT)
        elif source == VENDOR_MANIFEST_PATH:
            relative = Path(source.name)
        elif source.is_relative_to(config.coord_root.resolve()):
            relative = Path('coord') / source.relative_to(config.coord_root.resolve())
        else:
            relative = Path('repo_mirror') / source.relative_to(source.anchor)
        target = (destination / relative).resolve()
        if not target.is_relative_to(destination) or target in sources:
            raise ValueError('Unsafe mirror target: ' + str(target))
        if target.is_relative_to(repo) and not any(target.is_relative_to(repo / 'data' / f)
                for f in ('rating_bundle', 'rating_models')):
            raise ValueError('Mirror target escapes allowed data directories')
        if file_sha256(source) != expected:
            raise ValueError('Mirror source changed: ' + str(source))
        plan.append((source, target, relative, expected))
    manifest_target = (destination / 'mirror_manifest.json').resolve()
    if not manifest_target.is_relative_to(destination) or manifest_target in sources:
        raise ValueError('Unsafe mirror manifest target')
    for source, target, relative, expected in plan:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if file_sha256(target) != expected:
            raise ValueError('Mirror verification failed: ' + str(target))
        entries.append({'source': str(source), 'path': str(relative), 'sha256': expected})
    result = {'release': file_sha256(config.manifest_path), 'files': entries}
    manifest_target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return result


def main(argv=None, *, config=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--audit', action='store_true')
    group.add_argument('--mirror', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    config = config or RatingEngineConfig()
    if args.mirror:
        result = mirror_bundle(config, args.mirror)
        code = 0
    else:
        result = audit_bundle(config)
        code = int(bool(result['unexpected_mismatch'] or result['missing'] or
                        any(p['status'] != 'ok' for p in result['patch_checks'])))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.mirror:
        print(f"Mirrored {len(result['files'])} verified files to {args.mirror}")
    else:
        print(f"Checked {result['checked_count']}: ok={result['ok_count']} allowed_drift={len(result['allowed_drift'])} mismatch={len(result['unexpected_mismatch'])} missing={len(result['missing'])}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
