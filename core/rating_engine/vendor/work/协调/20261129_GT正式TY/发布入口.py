"""Run the frozen market-only GT TY release."""
import json
from pathlib import Path
from core.rating_engine.manifest import read_nested_release
import runpy
import sys

HERE = Path(__file__).resolve().parent
MANIFEST = HERE/'发布封存.json'


def main(expected_release):
    manifest = read_nested_release(MANIFEST)
    worker = runpy.run_path(manifest['market_runtime'])['Worker']()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            dataset = json.loads(line)
            if dataset['period'] != '1h' or len(dataset['bars']) < 97:
                raise ValueError('至少需要 97 根冻结小时线')
            outcome = worker.rate(dataset)
            outcome['release'] = expected_release
            print(json.dumps(outcome, ensure_ascii=False, allow_nan=False), flush=True)
