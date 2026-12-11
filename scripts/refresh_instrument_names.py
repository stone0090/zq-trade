"""Explicitly fill missing display names; does not fetch K-lines or run analysis."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock_ids', nargs='+', help='1 to 100 existing stock record IDs')
    args = parser.parse_args()
    from web.services.stock_names import refresh_missing_names
    print(json.dumps(refresh_missing_names(args.stock_ids), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
