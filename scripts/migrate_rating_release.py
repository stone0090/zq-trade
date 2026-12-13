"""Copy the verified reseal projections and atomically bind a SQLite GT view."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.rating_engine.config import BASE_RELEASE, RELEASE_SHA, RatingEngineConfig
from core.rating_engine.manifest import verify_manifest
from core.rating_engine.seal import canonical
from scripts.verify_rating_parity import unique_json
from web.services.gt_rating import _INPUT_JOINS, switch_view
from web.services.gt_rating_display import approved_dl_basis, dl_release_basis, entry, market_digest
from web.services.gt_rule_versions import snapshot_from_connection

EXPECTED_ROWS = 243
ADJUDICATED_ID = 'c57a240d-6b6d-4dd1-b005-05580dc4363a'
BOUNDARIES = {'ZTS': False, '688343': False, 'MSTR': False, '600820': True}
# The 243 baseline projections independently matched by the Phase 3 parity gate.
APPROVED_PROJECTION_SHA = '76aa223df1177a650398ee68082753e1e9e2be45e70a2db90edae0e2279f5270'


def bound_rows(conn, release):
    count = conn.execute('SELECT count(*) FROM gt_current_ratings WHERE release=?', (release,)).fetchone()[0]
    # Count over every view row: duplicate prepared inputs must also fail the gate.
    rows = conn.execute(
        'SELECT s.id, s.symbol, r.input_sha, r.source_sha, r.cutoff, r.result_json '
        + _INPUT_JOINS.format(release='?') + ' WHERE s.is_gt_sample=1 OR r.stock_id IS NOT NULL ORDER BY s.id',
        (release,)).fetchall()
    keys = {(row['id'], row['cutoff'], row['source_sha']) for row in rows}
    if (count != EXPECTED_ROWS or len(rows) != EXPECTED_ROWS or len(keys) != EXPECTED_ROWS
            or len({row['id'] for row in rows}) != EXPECTED_ROWS
            or any(row['result_json'] is None for row in rows)):
        raise ValueError(f'Release {release} must have {EXPECTED_ROWS} uniquely bound GT rows '
                         f'(stored={count}, view={len(rows)}, unique bindings={len(keys)})')
    return rows


def resealed_rows(conn, rows):
    checked = set()
    approved = []
    for row in rows:
        result = unique_json(row['result_json'])
        prediction = result['prediction']
        if result['release'] != BASE_RELEASE or result['record'] != prediction['entry_sha']:
            raise ValueError(f'Historical release or entry identity differs: {row["id"]}')
        boundary = result.get('dl_boundary')
        symbol = row['symbol']
        if symbol in BOUNDARIES:
            if ('dl_boundary' in result) != BOUNDARIES[symbol] or (
                    BOUNDARIES[symbol] and not (isinstance(boundary, dict) and boundary.get('previous_balance'))):
                raise ValueError(f'DL boundary projection differs: {symbol}')
            checked.add(symbol)
        snapshot = snapshot_from_connection(conn, row['id'])
        dataset = snapshot['dataset']
        if market_digest(dataset) != row['input_sha'] or snapshot['sha256'] != row['input_sha']:
            raise ValueError(f'Frozen input SHA differs: {row["id"]}')
        source_sha = (snapshot.get('historical_source') or {}).get('original_frozen_sha256') or snapshot['sha256']
        if source_sha != row['source_sha'] or dataset['cutoff'] != row['cutoff'] or dataset['symbol'] != symbol:
            raise ValueError(f'Frozen input binding differs: {row["id"]}')
        try:
            entry(dataset, prediction)
        except ValueError as exc:
            raise ValueError(f'Frozen entry SHA or selection differs: {row["id"]}') from exc
        if row['id'] == ADJUDICATED_ID:
            adjudication = result['adjudication']
            if (symbol != '601995' or adjudication['span'] != [164, 233] or not adjudication['reason']
                    or prediction['bar'] != 236 or prediction['direction'] != 'short'
                    or prediction['group'] != '近两周没机会'):
                raise ValueError('601995 adjudication differs from the approved frozen entry')
            approved_dl_basis(snapshot, prediction, adjudication)
            checked.add(symbol)
        elif 'adjudication' in result:
            raise ValueError(f'Unexpected adjudication: {row["id"]}')
        if 'dl_boundary' in result:
            dl_release_basis(dataset, prediction, boundary)
        approved.append((row['id'], row['input_sha'], row['source_sha'], row['cutoff'], result))
        yield (row['id'], RELEASE_SHA, row['input_sha'], row['source_sha'], row['cutoff'],
               json.dumps({**result, 'release': RELEASE_SHA}, ensure_ascii=False, allow_nan=False))
    if checked != {*BOUNDARIES, '601995'}:
        raise ValueError('Required DL boundaries or 601995 adjudication are absent')
    if sha256(canonical(approved)).hexdigest() != APPROVED_PROJECTION_SHA:
        raise ValueError('Baseline rows differ from the approved GT projections')


def migrate(database, *, rollback=None):
    database = database.resolve(strict=True)
    release = RELEASE_SHA if rollback is None else rollback
    if not re.fullmatch(r'[0-9a-f]{64}', release):
        raise ValueError('Invalid rating release SHA')
    if rollback is None:
        verify_manifest(RatingEngineConfig.vendored())
    with closing(sqlite3.connect(database.as_uri() + '?mode=rw', uri=True, timeout=30)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        inserted = 0
        if rollback is None:
            expected = list(resealed_rows(conn, bound_rows(conn, BASE_RELEASE)))
            inserted = conn.executemany('''INSERT INTO gt_current_ratings VALUES (?,?,?,?,?,?)
                                ON CONFLICT(stock_id, release, input_sha) DO NOTHING''', expected).rowcount
            actual = {(row['id'], row['input_sha']): (row['source_sha'], row['cutoff'],
                                                     canonical(unique_json(row['result_json'])))
                      for row in bound_rows(conn, release)}
            for stock_id, _, input_sha, source_sha, cutoff, result in expected:
                if actual.get((stock_id, input_sha)) != (source_sha, cutoff, canonical(json.loads(result))):
                    raise ValueError(f'Resealed projection differs: {stock_id}')
        else:
            bound_rows(conn, release)
        switch_view(conn, release)
        return {'release': release, 'bound_rows': EXPECTED_ROWS, 'inserted': inserted,
                'rollback': rollback is not None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--rollback', metavar='OLD_RELEASE_SHA')
    args = parser.parse_args(argv)
    try:
        result = migrate(args.db, rollback=args.rollback)
    except (OSError, ValueError, LookupError, TypeError, AttributeError, sqlite3.Error) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({'ok': True, **result}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
