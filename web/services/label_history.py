"""Retain label revisions and guard source corrections against stale edits."""
import hashlib
import json
import uuid
from datetime import datetime

FIELDS = tuple(x for d in ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')
               for x in (d+'_grade', d+'_note')) + ('verdict', 'reason')


def payload(row):
    return {k: row[k] for k in FIELDS} if row else None


def fingerprint(row):
    return hashlib.sha256(json.dumps(payload(row), ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def migrate(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS label_revision_history (
        id TEXT PRIMARY KEY, stock_id TEXT NOT NULL,
        before_json TEXT, after_json TEXT,
        before_sha256 TEXT NOT NULL, after_sha256 TEXT NOT NULL,
        revision_reason TEXT NOT NULL, created_at TEXT NOT NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_label_revision_stock ON label_revision_history(stock_id,created_at)')


def record(conn, stock_id, before, after, reason=None):
    if payload(before) == payload(after):
        return
    migrate(conn)
    conn.execute('INSERT INTO label_revision_history VALUES(?,?,?,?,?,?,?,?)',
                 (uuid.uuid4().hex, stock_id,
                  json.dumps(dict(before), ensure_ascii=False) if before else None,
                  json.dumps(dict(after), ensure_ascii=False) if after else None,
                  fingerprint(before), fingerprint(after), reason or 'normal-label-save',
                  datetime.now().astimezone().isoformat()))
