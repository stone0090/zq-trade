"""Conservative runtime garbage collection. Reporting is the default."""
import argparse
import json
import os
import shutil
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTECTED_NAMES = frozenset({'zqtrade.db', 'normal_quote_cache', 'gt-rating',
                             'gt-samples', 'provider_sources'})
TEST_DATABASES = ('test_enhancements.db', 'test_enhancements.db-shm',
                  'test_enhancements.db-wal')


def protected(path):
    return any(part in PROTECTED_NAMES or part.startswith('gt-') or
               part.startswith('zqtrade.db') for part in path.parts)


def safe_tree(path):
    """Never follow links or remove a protected descendant via rmtree."""
    if path.is_symlink() or protected(path):
        return False
    if path.is_dir():
        return all(safe_tree(child) for child in path.iterdir())
    return path.is_file()


def old_tree(path, cutoff):
    return path.stat().st_mtime < cutoff and (not path.is_dir() or all(
        old_tree(child, cutoff) for child in path.iterdir()))


def reference_paths(db_path, root, charts_dir):
    # mode=ro prevents accidental database creation; query_only forbids writes.
    with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as connection:
        connection.execute('PRAGMA query_only = ON')
        references = set()
        for table in ('stocks', 'scan_results'):
            for (value,) in connection.execute(f'SELECT chart_path FROM {table}'):
                if not value:
                    continue
                path = Path(value)
                # Support absolute paths, repo-relative paths and stored basenames.
                choices = [path] if path.is_absolute() else [root / path, charts_dir / path]
                references.update(os.path.realpath(p) for p in choices)
        return references


def cleanup(root=ROOT, db_path=None, charts_dir=None, logs_dir=None,
            min_age_hours=24.0, apply=False):
    if not 0 <= min_age_hours < float('inf'):
        raise ValueError('min-age-hours must be a finite nonnegative number')
    root = Path(root).resolve()
    db_path = Path(db_path or root / 'data/zqtrade.db').absolute()
    charts_dir = Path(charts_dir or root / 'charts/web').absolute()
    logs_dir = Path(logs_dir or root / 'logs').absolute()
    # Explicit overrides are allowed only within the selected repository/test root.
    for path in (db_path, charts_dir, logs_dir):
        if not path.resolve().is_relative_to(root):
            raise ValueError(f'Path outside root: {path}')
    for path in (charts_dir, logs_dir):
        if protected(path) or protected(path.resolve()) or path.resolve() == root or path.resolve() == (root / 'data').resolve():
            raise ValueError(f'Unsafe cleanup directory: {path}')
    protected_paths = {db_path.resolve(), (root / 'logs/application.log').resolve(),
                       (logs_dir / 'application.log').resolve()}

    def safe_candidate(path):
        resolved = path.resolve()
        return (not protected(resolved) and safe_tree(path) and
                not any(p == resolved or p.is_relative_to(resolved) for p in protected_paths))

    cutoff = time.time() - min_age_hours * 3600
    candidates = []
    errors = []

    def add(path, category, age_required=False):
        if (path.exists() and path.resolve().is_relative_to(root) and safe_candidate(path)
                and (not age_required or old_tree(path, cutoff))):
            candidates.append((path, category))

    for path in root.iterdir():
        if path.name != 'logs' and path.name.startswith('logs') and path.is_dir():
            add(path, 'malformed_logs')
    if logs_dir.is_dir() and not logs_dir.is_symlink():
        for path in logs_dir.iterdir():
            # Old log files and debug directories only, not arbitrary files.
            if path.is_dir() or path.name.endswith('.log') or '.log.' in path.name:
                add(path, 'expired_logs', True)
    try:
        references = reference_paths(db_path, root, charts_dir)
    except (sqlite3.Error, OSError, ValueError) as exc:
        # Without BOTH reference tables no chart is safe to delete.
        errors.append(f'Chart cleanup skipped: {exc}')
    else:
        if charts_dir.is_dir() and not charts_dir.is_symlink():
            for path in charts_dir.iterdir():
                if path.is_file() and path.suffix == '.png' and os.path.realpath(path) not in references:
                    add(path, 'orphan_charts', True)
    for name in TEST_DATABASES:
        add(root / 'data' / name, 'test_database')
    entries = []
    for path, category in candidates:
        # Recheck immediately before removal; skip anything changed/protected.
        if not safe_candidate(path):
            continue
        size = sum(p.stat().st_size for p in path.rglob('*') if p.is_file()) if path.is_dir() else path.stat().st_size
        entry = {'path': str(path), 'category': category, 'bytes': size, 'deleted': False}
        if apply:
            if category in ('expired_logs', 'orphan_charts') and not old_tree(path, cutoff):
                continue
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            entry['deleted'] = True
        entries.append(entry)
    return {'mode': 'apply' if apply else 'dry-run', 'count': len(entries),
            'bytes': sum(e['bytes'] for e in entries), 'entries': entries, 'errors': errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--apply', action='store_true')
    parser.add_argument('--min-age-hours', type=float, default=24.0)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--root', type=Path, default=ROOT)
    for name in ('db-path', 'charts-dir', 'logs-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args(argv)
    try:
        report = cleanup(args.root, args.db_path, args.charts_dir, args.logs_dir,
                         args.min_age_hours, args.apply)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['mode']}: {report['count']} entries, {report['bytes']} bytes")
        for entry in report['entries']:
            print(f"  {entry['category']}: {entry['path']}")
        for error in report['errors']:
            print(error)
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
