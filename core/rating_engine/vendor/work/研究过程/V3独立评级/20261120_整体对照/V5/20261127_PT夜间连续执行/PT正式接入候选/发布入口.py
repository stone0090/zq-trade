"""Expose the accepted PT runtime through the standard GT rating stdin contract."""
from core.rating_engine.manifest import read_nested_release
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / '发布封存.json'


def main(release):
    manifest = read_nested_release(MANIFEST)
    runtime = runpy.run_path(str(HERE / '行情入口.py'))
    view = runpy.run_path(str(HERE / '展示取证.py'))
    worker = runtime['Worker']()
    facts = view['observe'](worker)
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            dataset = json.loads(line)
            if dataset['period'] != '1h' or len(dataset['bars']) < 97:
                raise ValueError('至少需要 97 根冻结小时线')
            facts.clear()
            result = worker.rate(dataset)
            result['basis'] = view['presentation'](result, facts)
            if result['base_release'] != manifest['base_release']:
                raise ValueError('PT 正式评级底座与封存不一致')
            result['release'] = release
            print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
