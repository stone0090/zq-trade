"""Validate by default; --apply installs metadata after an SQLite backup."""
import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web import config
from web.services.gt_context_import import import_audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('--db-path', type=Path, default=config.DB_PATH)
    parser.add_argument('--audit-dir', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    args.audit_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime('%Y%m%dT%H%M%S%f')
    backup = None
    if args.apply:
        # Validate before creating the backup; validate again inside the write transaction.
        import_audit(args.ledger, args.db_path)
        backup = args.audit_dir / (stamp + '-before.db')
        with sqlite3.connect('file:' + str(args.db_path.resolve()) + '?mode=ro', uri=True) as source:
            with sqlite3.connect(backup) as target:
                source.backup(target)
    receipt = import_audit(args.ledger, args.db_path, apply=args.apply)
    receipt.update(recorded_at=datetime.now().astimezone().isoformat(),
                   ledger_path=str(args.ledger.resolve()),
                   ledger_sha256=hashlib.sha256(args.ledger.read_bytes()).hexdigest(),
                   db_path=str(args.db_path.resolve()), backup_path=str(backup) if backup else None)
    (args.audit_dir / (stamp + '-receipt.json')).write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
