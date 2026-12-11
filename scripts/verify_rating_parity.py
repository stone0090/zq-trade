"""Read-only golden replay; never installs or writes a rating."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RELEASE = 'e8376b032a7d0ab0f42b98c2c9938b1eab529abcf2e482d7002196b68d82feab'
STAGE = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py')
SPECIAL = ('platform_recovery', 'platform_short_window', 'reentered_parent', 'platform_prelaunch',
           'reselected_platform', 'joint_platform', 'dl_boundary', 'sf_prelaunch_rebounds')
FIELDS = ('prediction', 'sf_observation', 'ty_observation', 'ty_reason', 'dn_reason')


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
                result.append({'field': path, 'expected': expected.get(key), 'actual': actual.get(key), 'missing': True})
            else:
                result.extend(differences(expected[key], actual[key], path))
        return result
    if expected != actual:
        return [{'field': prefix, 'expected': expected, 'actual': actual}]
    return []


def compare(expected, actual):
    diffs = []
    for field in (*FIELDS, *(key for key in SPECIAL if key in actual)):
        if (field in expected) != (field in actual):
            diffs.append({'field': field, 'expected': expected.get(field), 'actual': actual.get(field), 'missing': True})
        else:
            diffs.extend(differences(expected.get(field), actual.get(field), field))
    adjudication = expected.get('adjudication')
    # Human intervention can change grades/observations; retain every difference,
    # but separate this row from unadjudicated worker regressions.
    identity_fields = {'prediction.bar', 'prediction.direction', 'prediction.entry_sha'}
    identity_drift = any(d['field'] in identity_fields for d in diffs)
    return {'differences': diffs, 'adjudication': adjudication,
            'adjudication_note': ('Human override; rating/evidence differences require separate review; '
                                  'input identity differences remain failures.') if adjudication else None,
            'status': 'adjudicated' if adjudication and diffs and not identity_drift else 'different' if diffs else 'equal'}


def verify(rows, read_input, worker):
    results = []
    for row in rows:
        actual = worker(read_input(row))
        result = compare(json.loads(row['result_json']), actual)
        results.append({'stock_id': row['stock_id'], **result})
    counts = {status: sum(r['status'] == status for r in results)
              for status in ('equal', 'different', 'adjudicated')}
    return {'total': len(results), **counts, 'adjudication_count': sum(bool(r['adjudication']) for r in results),
            'results': results}, int(bool(counts['different']))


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


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--release', default=RELEASE)
    p.add_argument('--worker', type=Path, default=STAGE)
    p.add_argument('--allow-known-nonrating-drift', action=argparse.BooleanOptionalAction, default=None)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--limit', type=int)
    group.add_argument('--ids')
    group.add_argument('--all', action='store_true')
    p.add_argument('--json', action='store_true')
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.limit is not None and args.limit < 1:
        raise ValueError('--limit must be positive')
    allow = args.allow_known_nonrating_drift
    if allow is None:
        allow = args.worker.resolve() == STAGE and args.release == RELEASE
    database = ROOT / 'data/zqtrade.db'
    with closing(connect(database)) as db:
        rows = load_rows(db, args.release, args.ids.split(',') if args.ids else None, args.limit)
    if not rows:
        raise ValueError('No golden records for requested release')
    drift = []
    completed = 0
    def worker(value):
        nonlocal completed
        print(f'Replaying {completed+1}/{len(rows)}', file=sys.stderr, flush=True)
        outcome = run_worker(args.worker, value, allow)
        drift.extend(outcome['drift'])
        completed += 1
        return outcome['receipt']
    summary, code = verify(rows, lambda row: snapshot(database, row), worker)
    summary.update(release=args.release, worker=str(args.worker), known_nonrating_drift=sorted(set(drift)),
                   special_counts={k: sum(k in json.loads(r['result_json']) for r in rows) for k in SPECIAL})
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"total={summary['total']} equal={summary['equal']} different={summary['different']} adjudicated={summary['adjudicated']}")
        print('Known nonrating SHA exceptions (memory only): ' + ', '.join(summary['known_nonrating_drift']))
        print('Special cases: ' + json.dumps(summary['special_counts'], ensure_ascii=False))
        print(f"Human adjudication records={summary['adjudication_count']}; original worker does not emit adjudication overrides.")
        for result in summary['results']:
            if result['differences']:
                print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f'Environment/input failure: {exc}', file=sys.stderr)
        raise SystemExit(2)
