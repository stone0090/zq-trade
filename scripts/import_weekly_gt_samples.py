"""Explicit offline GT import. Back up the database before a production run."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package_id')
    parser.add_argument('--db-path', type=Path, help='Defaults to configured DB_PATH')
    parser.add_argument('--source-root', type=Path, help='Imported immutable candidate directory')
    parser.add_argument('--charts-dir', type=Path)
    parser.add_argument('--evidence-dir', type=Path)
    args = parser.parse_args()
    from web.services.gt_samples import import_weekly_samples
    result = import_weekly_samples(args.package_id, db_path=args.db_path,
                                  root=args.source_root, charts_dir=args.charts_dir,
                                  evidence_dir=args.evidence_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
