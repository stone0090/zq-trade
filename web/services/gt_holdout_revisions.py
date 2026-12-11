"""Append-only human revisions which are separate from the sealed test references."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

from web import config


class RevisionConflict(ValueError):
    pass


def database_path():
    return config.DATA_DIR / 'gt-holdout-label-revisions.sqlite3'


def _record(row):
    return {'revision': row['revision'], 'saved_at': row['saved_at'],
            'label': json.loads(row['label_json'])}


def history(batch, ident, *, review=False):
    table = 'reviews' if review else 'revisions'
    path = database_path()
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
            return []
        rows = conn.execute(
            f'SELECT revision,saved_at,label_json FROM {table} '
            'WHERE batch=? AND case_id=? ORDER BY revision DESC', (batch, ident))
        return [_record(row) for row in rows]


def latest_labels(*, review=False):
    table = 'reviews' if review else 'revisions'
    path = database_path()
    if not path.is_file():
        return {}
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
            return {}
        rows = conn.execute(f'''SELECT r.* FROM {table} r
            JOIN (SELECT batch,case_id,MAX(revision) AS revision FROM {table} GROUP BY batch,case_id) latest
            USING (batch,case_id,revision)''')
        return {row['case_id']: _record(row)['label'] for row in rows}


def save(batch, ident, previous, label, *, reference_revision=None):
    table = 'revisions' if reference_revision is None else 'reviews'
    path = database_path()
    signature = json.dumps(label, ensure_ascii=False, sort_keys=True, allow_nan=False)
    with closing(sqlite3.connect(path, timeout=10)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(f'''CREATE TABLE IF NOT EXISTS {table} (
            batch TEXT NOT NULL, case_id TEXT NOT NULL, revision INTEGER NOT NULL,
            saved_at TEXT NOT NULL, label_json TEXT NOT NULL,
            PRIMARY KEY (batch, case_id, revision))''')
        if reference_revision is not None:
            has_reference = conn.execute("SELECT 1 FROM sqlite_master WHERE name='revisions'").fetchone()
            latest_reference = conn.execute(
                'SELECT COALESCE(MAX(revision),0) FROM revisions WHERE batch=? AND case_id=?',
                (batch, ident),
            ).fetchone()[0] if has_reference else 0
            if str(latest_reference) != reference_revision:
                raise RevisionConflict('标注已有更新，请刷新后再提交')
        current = conn.execute(f'SELECT COALESCE(MAX(revision),0) FROM {table} WHERE batch=? AND case_id=?',
                               (batch, ident)).fetchone()[0]
        if current != previous:
            raise RevisionConflict('这条标注已有更新，请刷新页面后再保存')
        number = current + 1
        saved_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        conn.execute(f'INSERT INTO {table} VALUES (?,?,?,?,?)', (batch, ident, number, saved_at, signature))
    return {'revision': number, 'saved_at': saved_at, 'label': label}
