"""Publish GT review scope for the detail API and browser from one read-only snapshot."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from web.services.gt_context import digest


LABEL_KEYS = ('verdict', 'reason', *(f'{dim}_{kind}' for dim in ('dl','pt','lk','sf','ty','dn')
                                    for kind in ('grade','note')))
CONTEXT_KEYS = ('schema','review_status','time_status','teacher_decision_time','direction',
                'direction_status','source_price_basis_status')


def publish(database, ledger, output, api_output=None):
    rows = {row['stock_id']: row for row in ledger['rows']}
    if len(rows) != len(ledger['rows']):
        raise ValueError('duplicate review sample')
    result = {}
    api_result = {}
    with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        found = connection.execute(
            "SELECT s.id, s.score_card_json, g.review_json FROM stocks s "
            "JOIN gt_context_reviews g ON g.stock_id=s.id WHERE s.is_gt_sample=1").fetchall()
        for stock in found:
            key = stock['id']
            if key not in rows:
                continue
            row = rows[key]
            label, = [dict(item) for item in connection.execute('SELECT * FROM labels WHERE stock_id=?',(key,))]
            context = json.loads(stock['review_json'])
            price = json.loads(stock['score_card_json'])['input_evidence']
            if (digest(label)!=row['label_sha256'] or digest(context)!=row['review_sha256']
                    or price['sha256']!=row['freeze'][0]['sha256']
                    or digest(price['dataset'])!=price['sha256']):
                raise ValueError(f'review snapshot stale for {row["symbol"]}')
            dimensions = {}
            for name, dimension in row['dimensions'].items():
                answer = dimension['teacher_answer']
                dimensions[name] = {'status':dimension['status'],'reason':dimension['reason'],
                                    'teacher_answer':({k:answer[k] for k in ('kind','value')} if answer else None)}
            result[key] = {
                'group': row['group'],
                'input_sha256':price['sha256'],
                'label_sha256':digest({k:label[k] for k in LABEL_KEYS}),
                'teacher_context':{k:context[k] for k in CONTEXT_KEYS if k in context},
                'dimensions':dimensions,
            }
            api_result[key] = {
                'original_input_sha256': price['sha256'],
                'label_sha256': row['label_sha256'],
                'review_sha256': row['review_sha256'],
                'dimensions': dimensions,
            }
    if set(result)!=set(rows):
        raise ValueError('case identity differs from the published ledger')
    if api_output is not None:
        write_snapshot(api_output, api_result)
    write_snapshot(output, result)
    print(f'published {len(result)} cases')


def write_snapshot(output, records):
    stream = NamedTemporaryFile('w', encoding='utf-8', dir=output.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(records, stream, ensure_ascii=False, separators=(',', ':'))
            stream.write('\n')
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--api-output', type=Path)
    args = parser.parse_args()
    paths = [args.database, args.ledger, args.output]
    if args.api_output is not None:
        paths.append(args.api_output)
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error('inputs and outputs must be distinct files')
    publish(args.database, json.loads(args.ledger.read_text()), args.output, args.api_output)
