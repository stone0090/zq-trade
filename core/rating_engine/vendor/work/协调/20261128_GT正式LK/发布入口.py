"""Serve the verified LK market runtime through the existing GT worker contract."""
import json
from pathlib import Path
from core.rating_engine.manifest import read_nested_release
import runpy
import sys

MANIFEST = Path(__file__).with_name('发布封存.json')


def main(expected_release):
    manifest = read_nested_release(MANIFEST)
    worker = runpy.run_path(manifest['market_runtime'])['Worker']()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            dataset = json.loads(line)
            if dataset['period'] != '1h' or len(dataset['bars']) < 97:
                raise ValueError('至少需要 97 根冻结小时线')
            outcome = worker.rate(dataset)
            current = outcome['prediction']
            pt = worker.last_pt
            previous = pt['prediction']
            if outcome['input_sha'] != pt['input_sha'] or any(current[k] != previous[k]
                    for k in ('bar', 'direction', 'entry_sha')) or any(current['grades'][k] != previous['grades'][k]
                    for k in ('dl', 'pt')):
                raise ValueError('LK 发布改变了冻结入口或 DL/PT')
            basis = worker.display['presentation'](pt, worker.pt_capture)
            changed = [d for d in current['grades'] if current['grades'][d] != previous['grades'][d]]
            basis['changed_dimensions'] = list(dict.fromkeys(basis['changed_dimensions'] + changed))
            if 'lk' in changed:
                old_lk, new_lk = previous['grades']['lk'], current['grades']['lk']
                basis['lk_line'] = f'同一冻结收线的纯行情轮廓复核将 LK 从 {old_lk} 调整为 {new_lk}。'
            receipt = dict(release=expected_release, prediction=current, input_sha=outcome['input_sha'], basis=basis)
            print(json.dumps(receipt, ensure_ascii=False, allow_nan=False), flush=True)
