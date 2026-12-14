"""Read-only PT acceptance replay against frozen references and saved predictions."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, nullcontext
import json
import multiprocessing
import os
from pathlib import Path
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.verify_rating_parity import BATCH_COUNTS, connect, sealed_batch

BASE = 'ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf'
FIXED = ('blind-dl-entry-v1', 'blind-sf-stages-v1', 'sf-ready-20261128')
SUITES = {'fixed33': FIXED, 'independent60': ('hourly-review-20261209',),
          'regression276': ('sqlite', *FIXED)}
DIMS = ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')
NO = '近两周没机会'
GROUPS = {NO, '近日有机会', '近1周有机会', '近2周有机会'}


def select(rows, ids):
    if ids is None:
        return rows
    wanted = {s.strip().upper() for s in ids.split(',')}
    missing = wanted.copy()
    result = []
    for row in rows:
        hits = wanted.intersection((row['symbol'].upper(), row['id'].upper()))
        if hits:
            missing.difference_update(hits)
            result.append(row)
    if missing:
        raise ValueError(f'Unknown IDs or symbols: {sorted(missing)}')
    return result


def prediction(receipt):
    p = receipt['prediction']
    reasons = {k: v for k, v in receipt.items() if k.endswith('_reason') and v}
    if p.get('reason') or receipt.get('reason'):
        reasons['reason'] = p.get('reason') or receipt['reason']
    return dict(entry_bar=p['bar'], direction=p['direction'], grades=p['grades'],
                group=p['group'], reason=reasons or None)


def inventory(db, data, batches, release, ids):
    from web.services.gt_rating import load_holdout_batch
    from web.services.gt_rule_versions import snapshot_from_connection

    rows = []
    for batch in batches:
        start = len(rows)
        if batch == 'sqlite':
            groups = {}
            for ident, name in db.execute('SELECT stock_id,name FROM stock_tags JOIN tags ON tags.id=tag_id'):
                if name in GROUPS:
                    groups.setdefault(ident, set()).add(name)
            sql = """SELECT s.id,s.symbol,l.*,r.input_sha,r.result_json
                     FROM stocks s JOIN gt_current_ratings r ON r.stock_id=s.id
                     LEFT JOIN labels l ON l.stock_id=s.id
                     WHERE s.is_gt_sample=1 AND r.release=? ORDER BY s.id"""
            for row in db.execute(sql, (release,)):
                ident = row['id']
                tags = groups.get(ident, set())
                ref = dict(grades={d: row[d+'_grade'] for d in DIMS},
                           group=next(iter(tags)) if len(tags) == 1 else None)
                receipt = json.loads(row['result_json'])
                if receipt['release'] != release:
                    raise ValueError(ident)
                rows.append(dict(id=ident, symbol=row['symbol'], suite=batch, reference=ref,
                                 baseline=prediction(receipt), sha=row['input_sha']))
                if receipt.get('adjudication'):
                    rows[-1]['adjudication'] = receipt['adjudication']
        else:
            members, cards = sealed_batch(data / 'gt-holdout' / batch, batch)
            preds, inputs = load_holdout_batch(data, batch, release)
            if not members.keys() == cards.keys() == preds.keys():
                raise ValueError(f'Invalid frozen batch: {batch}')
            receipts = json.loads((data/'gt_rating_results'/release/(batch+'.json')).read_bytes())
            for ident, card in cards.items():
                market = inputs[ident]['dataset']
                if any(market[k] != card[k] for k in ('symbol', 'market', 'cutoff')):
                    raise ValueError(ident)
                ref = dict(grades=card['grades'], group=card['opportunity_group'])
                rows.append(dict(id=ident, symbol=card['symbol'], suite=batch, reference=ref,
                                 baseline=prediction(receipts[ident]), market=market))
        if len({r['id'] for r in rows[start:]}) != BATCH_COUNTS[batch] or len(rows)-start != BATCH_COUNTS[batch]:
            raise ValueError(f'Unexpected membership: {batch}')
    selected = select(rows, ids)
    for row in selected:
        if row['suite'] == 'sqlite':
            snap = snapshot_from_connection(db, row['id'])
            if snap['sha256'] != row.pop('sha'):
                raise ValueError(f"Frozen input differs: {row['id']}")
            if 'adjudication' in row and row['adjudication']['input_sha'] != snap['sha256']:
                raise ValueError(f"Adjudicated input differs: {row['id']}")
            row['market'] = snap['dataset']
    return selected


def initialize(unsealed):
    global runtime
    from core.rating_engine import pipeline
    config = pipeline.RatingEngineConfig.vendored()
    if not unsealed:
        pipeline.verify_manifest(config, strict=True)
    runtime = pipeline.build_runtime(config, verify=not unsealed)


def evaluate(market, review=False):
    from core.rating_engine.pipeline import evaluate_market
    reply = evaluate_market(market, runtime=runtime)
    return reply if review else prediction(reply)


def record_candidate(row, market, result):
    if 'adjudication' not in row:
        row['candidate'] = result
        return
    # Compare like-for-like with the GT library. The parity verifier rejects
    # drift in the frozen input, entry or native grades before projection.
    from scripts.verify_rating_parity import (ADJUDICATION_SOURCE, ADJUDICATION_SHA,
                                             approved_reply, read_json)
    ident, symbol, evidence = row['id'], row['symbol'], row['adjudication']
    approvals, _ = read_json(ADJUDICATION_SOURCE, ADJUDICATION_SHA)
    approval, = (item for item in approvals if item['id'] == ident)
    case = SimpleNamespace(id=ident, symbol=symbol, value=dict(dataset=market, sha256=evidence['input_sha']))
    projected = approved_reply(case, result, approval)
    if projected['adjudication'] != evidence:
        raise ValueError(f'Adjudication differs: {ident}')
    row['native_candidate'] = prediction(result)
    row['candidate'] = prediction(projected)


def score(actual, expected):
    checks = [actual['grades'].get(d) == expected['grades'][d] for d in DIMS
              if expected['grades'].get(d) not in (None, '', '不适用', '未标注', '待复核')]
    group = expected['group']
    valid = group in GROUPS
    positive = valid and group != NO
    return dict(flat=(sum(checks), len(checks)),
                whole=(int(bool(checks) and all(checks)), int(bool(checks))),
                group=(int(valid and actual['group'] == group), int(valid)),
                opportunity=(int(positive and actual['group'] in GROUPS - {NO}), int(positive)),
                exact_opportunity=(int(positive and actual['group'] == group), int(positive)))


def summarize(rows):
    summary = {'count': len(rows), 'diff': 0, 'improved': 0, 'regressed': 0}
    for name, left, right in [('vs_reference', 'candidate', 'reference'),
                              ('baseline_vs_reference', 'baseline', 'reference'),
                              ('vs_baseline', 'candidate', 'baseline')]:
        scores = [score(r[left], r[right]) for r in rows]
        summary[name] = {}
        for key in scores[0]:
            matched, total = map(sum, zip(*(s[key] for s in scores)))
            summary[name][key] = dict(matched=matched, total=total,
                                      percent=round(100*matched/total, 2) if total else None)
        for row, values in zip(rows, scores):
            row[name] = values
    for row in rows:
        row['diff'] = [k for k, v in row['baseline'].items() if row['candidate'][k] != v]
        summary['diff'] += bool(row['diff'])
        delta = row['vs_reference']['flat'][0] - row['baseline_vs_reference']['flat'][0]
        row['change'] = 'improved' if delta > 0 else 'regressed' if delta < 0 else 'neutral'
        if delta:
            summary[row['change']] += 1
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT/'data')
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--suite', choices=SUITES)
    selection.add_argument('--ids')
    parser.add_argument('--workers', type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument('--unsealed-candidate', action='store_true')
    parser.add_argument('--baseline-release', default=BASE)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    data = args.data_dir.resolve()
    if args.workers < 1:
        parser.error('workers must be positive')
    if args.output and (args.output.resolve().is_relative_to(data)
                        or args.output.resolve().is_relative_to((ROOT/'data').resolve())
                        or (args.output.exists() and args.output.stat().st_nlink > 1)):
        parser.error('output must be outside data directories and not hard-linked')
    batches = SUITES.get(args.suite, tuple(BATCH_COUNTS))
    with closing(connect(data/'zqtrade.db')) if 'sqlite' in batches else nullcontext() as db:
        if db:
            db.execute('BEGIN')
        rows = inventory(db, data, batches, args.baseline_release, args.ids)
    with ProcessPoolExecutor(min(args.workers, len(rows)), initializer=initialize,
                             mp_context=multiprocessing.get_context('spawn'),
                             initargs=(args.unsealed_candidate,)) as pool:
        reviews = ['adjudication' in r for r in rows]
        markets = [r.pop('market') for r in rows]
        for row, market, result in zip(rows, markets, pool.map(evaluate, markets, reviews)):
            record_candidate(row, market, result)
    summary = dict(summarize(rows), baseline_release=args.baseline_release,
                   unsealed_candidate=args.unsealed_candidate)
    if args.output:
        args.output.write_text(json.dumps(dict(summary=summary, cases=rows), ensure_ascii=False,
                                          indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=None if args.json else 2))


if __name__ == '__main__':
    main()
