"""Restore legacy display charts from frozen rules; default is a read-only audit."""
import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from web import config
from web.services.analysis_chart import is_model_input, saved_analysis_chart


def fingerprint(row):
    return hashlib.sha256(json.dumps({k:v for k,v in row.items() if k!='chart_path'},
        ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    rows = [dict(row) for row in conn.execute('SELECT * FROM stocks WHERE chart_path IS NOT NULL')]
    targets = [row for row in rows if is_model_input(row['chart_path'])]
    print(json.dumps({'records':len(rows),'legacy_clean_charts':len(targets),'apply':args.apply}), flush=True)
    if not args.apply:
        return
    receipt = config.LOG_DIR/'acceptance/chart-annotation-repair'/datetime.now().strftime('%Y%m%d-%H%M%S-all')
    receipt.mkdir(parents=True, exist_ok=False)
    before = [dict(id=r['id'],symbol=r['symbol'],chart_path=r['chart_path'],unchanged_sha256=fingerprint(r)) for r in targets]
    (receipt/'before.json').write_text(json.dumps(before,ensure_ascii=False,indent=2))
    labels_before = list(conn.execute('SELECT * FROM labels ORDER BY id'))
    results = []
    with (receipt/'records.jsonl').open('w') as output:
        for i,row in enumerate(targets,1):
            item = dict(id=row['id'],symbol=row['symbol'],previous_chart=row['chart_path'])
            try:
                path = saved_analysis_chart(row, config.CHARTS_DIR)
                with conn:
                    changed = conn.execute('UPDATE stocks SET chart_path=? WHERE id=? AND chart_path=? AND score_card_json=? AND kline_end_time=?',
                        (str(path),row['id'],row['chart_path'],row['score_card_json'],row['kline_end_time'])).rowcount
                current = dict(conn.execute('SELECT * FROM stocks WHERE id=?',(row['id'],)).fetchone())
                if changed and fingerprint(current)!=fingerprint(row):
                    raise RuntimeError('图表以外字段发生变化，停止批量恢复')
                item.update(status='repaired' if changed else 'concurrent_update_skipped',chart_path=str(path))
            except (ValueError,KeyError,TypeError,StopIteration) as exc:
                item.update(status='needs_evidence',error=str(exc))
            results.append(item)
            output.write(json.dumps(item,ensure_ascii=False)+'\n');output.flush()
            if i%50==0 or i==len(targets):
                print(json.dumps({'processed':i,'total':len(targets),'repaired':sum(r['status']=='repaired' for r in results)}),flush=True)
    if [tuple(r) for r in labels_before] != [tuple(r) for r in conn.execute('SELECT * FROM labels ORDER BY id')]:
        raise RuntimeError('人工GT发生并发变化，请核对，脚本未修改GT')
    remaining = conn.execute("SELECT COUNT(*) FROM stocks WHERE chart_path LIKE '%/scan_evidence/%/input.png'").fetchone()[0]
    summary = dict(total=len(targets),repaired=sum(r['status']=='repaired' for r in results),
                   needs_evidence=[r for r in results if r['status']=='needs_evidence'],
                   remaining_clean_charts=remaining,human_gt_unchanged=True,model_requests=0,market_requests=0)
    (receipt/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps({'receipt':str(receipt),**summary},ensure_ascii=False),flush=True)


if __name__ == '__main__':
    main()
