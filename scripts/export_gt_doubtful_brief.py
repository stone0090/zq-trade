"""Export doubtful GT reviews without changing ratings, labels or review history."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DIMS = ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')
RELEASE = 'e8376b032a7d'


def open_readonly(db):
    conn = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA query_only = ON')
    return conn


def clean(value):
    return str(value or '').strip()


def collect_summary(db=ROOT / 'data/zqtrade.db', base_url='http://127.0.0.1:8000'):
    fields = ', '.join(f'g.{d}_grade AS sys_{d}, l.{d}_grade AS label_{d}' for d in DIMS)
    query = f'''SELECT t.stock_id, g.symbol, g.symbol_name, g.market,
        g.conclusion, g.kline_end_time, g.end_date, {fields},
        r.human_json, r.note, r.cutoff, r.created_at,
        l.verdict, l.reason AS label_reason
        FROM gt_annotation_review_tags t
        JOIN gt_rating_library g ON g.id = t.stock_id
        LEFT JOIN gt_annotation_reviews r ON r.id = (
            SELECT MAX(h.id) FROM gt_annotation_reviews h WHERE h.stock_id = t.stock_id)
        LEFT JOIN labels l ON l.id = (
            SELECT MAX(lh.id) FROM labels lh WHERE lh.stock_id = t.stock_id)
        WHERE t.status = 'doubtful' '''
    with closing(open_readonly(db)) as conn:
        raw = conn.execute(query).fetchall()
    rows = []
    for row in raw:
        try:
            human = json.loads(row['human_json'] or '{}')
        except (ValueError, TypeError):
            human = {}
        if not isinstance(human, dict):
            human = {}
        human_grades = {d: clean(human.get(f'{d}_grade')) for d in DIMS}
        system = {d: clean(row[f'sys_{d}']) for d in DIMS}
        labels = {d: clean(row[f'label_{d}']) for d in DIMS}
        diffs = [(d, system[d], human_grades[d]) for d in DIMS
                 if human_grades[d] and human_grades[d] != system[d]]
        filled = sum(bool(v) for v in human_grades.values())
        if not filled:
            bucket = 'human_note_only' if clean(human.get('reason')) or clean(row['note']) else 'human_empty'
        elif not diffs:
            bucket = 'human_matches_sys_all_filled'
        else:
            dim, sys_val, human_val = diffs[0]
            prefix = 'PT=C, LK' if dim == 'lk' and system['pt'] == 'C' else dim.upper()
            bucket = f'{prefix}: sys={sys_val} vs human={human_val}'
        conclusion = clean(row['conclusion'])
        direction = 'long' if '做多' in conclusion else 'short' if '做空' in conclusion else 'unknown'
        rows.append(dict(stock_id=row['stock_id'], symbol=clean(row['symbol']),
                         symbol_name=clean(row['symbol_name']), market=clean(row['market']),
                         cutoff=clean(row['cutoff']) or clean(row['kline_end_time']) or clean(row['end_date']),
                         review_cutoff=row['cutoff'], created_at=row['created_at'],
                         direction=direction, system_grades=system, human_grades=human_grades,
                         label_grades=labels, label_verdict=clean(row['verdict']),
                         label_reason=clean(row['label_reason']), human_reason=clean(human.get('reason')),
                         note=clean(row['note']), diffs=diffs, filled_count=filled, bucket=bucket,
                         url=base_url.rstrip('/') + '/stocks/' + quote(str(row['stock_id']), safe='')))
    rows.sort(key=lambda r: (r['bucket'], r['market'], r['symbol'], str(r['stock_id'])))
    db_path = Path(db).resolve()
    display_db = str(db_path.relative_to(ROOT)) if db_path.is_relative_to(ROOT) else str(db_path)
    return dict(release=RELEASE, db=display_db, total=len(rows),
                by_market=dict(sorted(Counter(r['market'] for r in rows).items())),
                by_direction=dict(sorted(Counter(r['direction'] for r in rows).items())),
                by_bucket=dict(sorted(Counter(r['bucket'] for r in rows).items(), key=lambda p: (-p[1], p[0]))),
                rows=rows)


def cell(value):
    return str(value if value is not None else '').replace('\\', '\\\\').replace('|', '\\|').replace('\r\n', '<br>').replace('\r', '<br>').replace('\n', '<br>')


def table(headers, rows):
    return '\n'.join('| ' + ' | '.join(cell(v) for v in row) + ' |'
                     for row in [headers, ['---'] * len(headers), *rows])


def grades(values):
    return ' / '.join(values[d] or '-' for d in DIMS)


def render_markdown(summary):
    out = ['# GT 存疑样本晨间决策简报', '',
           f"- Release：`{summary['release']}`",
           f"- 存疑样本总数：**{summary['total']}**",
           f"- DB：`{summary['db']}`", '',
           '1. **优先口径决策（`PT=C, LK: sys=B/C vs human=不适用`）** — 对应晨间「方案 1 vs 方案 2」确认。',
           '2. **版本已追平待核销（`human_matches_sys_all_filled`）** — `e8376b032a7d` 与人工已填六维完全一致，可直接复核确认。仅比较已填项，部分填写不代表六维齐全。',
           '3. **纯文字备注 / 未填档位（`human_note_only` / `human_empty`）**。',
           '4. **其余首分歧维度分组**。', '',
           '六维顺序：DL / PT / LK / SF / TY / DN；`-` 为未填。人工复核与 GT 参考独立展示；本简报不核销状态、不调整评级。', '']
    for title, counts, keys in [('按市场分布', summary['by_market'], ('cn', 'us', 'hk')),
                                ('按方向分布', summary['by_direction'], ('long', 'short'))]:
        names = list(keys) + sorted(set(counts) - set(keys))
        out += [f'## {title}', '', table([title, '样本数'], [(k, counts.get(k, 0)) for k in names]), '']
    out += ['## 按分歧分组汇总', '', table(['分组', '样本数'], list(summary['by_bucket'].items())), '']
    groups = defaultdict(list)
    for row in summary['rows']:
        groups[row['bucket']].append(row)
    for bucket in summary['by_bucket']:
        detail = []
        for r in groups[bucket]:
            label = grades(r['label_grades'])
            if r['label_verdict'] or r['label_reason']:
                label += '\n' + '；'.join(v for v in (r['label_verdict'], r['label_reason']) if v)
            detail.append([r['symbol'], r['symbol_name'], r['market'], r['cutoff'], r['direction'],
                           grades(r['system_grades']), grades(r['human_grades']), label,
                           '；'.join(f'{d.upper()}: sys={s or "-"} vs human={h}' for d, s, h in r['diffs']) or '无已填档位分歧',
                           '\n'.join(v for v in (r['human_reason'], r['note']) if v), f"[详情]({r['url']})"])
        out += [f'## {bucket}（{len(detail)}）', '', table(
            ['代码', '名称', '市场', 'Cutoff', '方向', f'系统六维 ({RELEASE})',
             '人工复核 (human_json)', 'GT参考 (labels)', '分歧明细', '人工备注', '链接'], detail), '']
    return '\n'.join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=ROOT / 'data/zqtrade.db')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    args = parser.parse_args(argv)
    # An output alias must never turn a read-only report into a DB overwrite.
    if args.output and (args.output.resolve() == args.db.resolve() or
                        (args.output.exists() and args.output.samefile(args.db))):
        parser.error('--output must not refer to the database')
    summary = collect_summary(args.db, args.base_url)
    markdown = render_markdown(summary)
    if args.output:
        args.output.write_text(markdown, encoding='utf-8')
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    elif not args.output:
        print(markdown)
    else:
        print(f"Exported {summary['total']} doubtful samples to {args.output}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
