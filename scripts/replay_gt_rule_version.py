"""Run one installed rule version on a saved GT snapshot in an isolated process."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web.services.gt_rule_versions import replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--app-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--stock-id', required=True)
    parser.add_argument('--version', choices=('V1', 'V2'), required=True)
    args = parser.parse_args()
    print(replay(args.db, args.app_root, args.out, args.stock_id, args.version))


if __name__ == '__main__':
    main()
