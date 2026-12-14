"""Read a frozen ten-case plan on stdin. Preflight one or two cases by default."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import gt_ai_control as ctl
from scripts.gt_ai_control import C, G, require

MODEL = 'gpt-6.3-astra/high'


def snapshot(db, args, plan, numbers):
    holdout = ctl.exclusions(args.db.parent / 'gt-holdout')
    lock, packets, config = ctl.prepare(db, plan, holdout)
    require(ctl.sha(lock) == args.lock_sha)
    require(any(v['version'] == plan['version'] and config.items() <= v.items()
                for v in C.list_versions(db)))
    selected = {}
    for n in numbers:
        key = dict(**plan['cases'][n-1], version=plan['version'], holdout=holdout)
        ref = reference(db, key, config)
        require(len(ref['attempts']) < 2 and
                all(a['status'] == 'failed' for a in ref['attempts']))
        selected[n] = (packets[n-1], key, config, ref)
    return selected


def reference(db, key, config):
    ref = C.read_reference(db, **key)
    require(config.items() <= ref['config'].items())
    require(all(ref[k] == key[k] for k in ('stock_id', 'entry', 'version')))
    return ref


def evaluate(packet):
    from scripts.gt_blind_runner import run
    raw, anchors, rendered = packet
    try:
        answer_bytes = run(rendered.decode(), timeout=420)
    except Exception:
        return dict(reason='RUNNER_ERROR')
    try:
        return G.validate(raw, answer_bytes, **anchors)
    except Exception as exc:
        code = exc.args[0] if isinstance(exc, ValueError) and exc.args else None
        if code in ('JSON', 'ANSWER', 'GRADES', 'DEPENDENCY', 'EVIDENCE', 'FACTS',
                    'FACT', 'NUMBER', 'VALUE', 'REASON', 'REFERENCE'):
            return dict(reason='INVALID_' + code)
        return dict(reason='INVALID_ANSWER')


def execute_case(args, plan, n, frozen):
    uri = args.db.as_uri()
    try:
        with closing(sqlite3.connect(uri + '?mode=rw', uri=True)) as db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                require(snapshot(db, args, plan, [n])[n] == frozen)
            packet, key, config, before = frozen
            result = evaluate(packet)
            with db:
                db.execute('BEGIN IMMEDIATE')
                require(snapshot(db, args, plan, [n])[n] == frozen)
                C.record_attempt(db, **key, **result)
                receipt = reference(db, key, config)
                require(receipt['attempts'][:-1] == before['attempts'])
                status = ('failed' if 'reason' in result else
                          'missing_evidence' if '证据不足' in result['grades'].values()
                          else 'computed')
                require(receipt['status'] == status and result.items() <= receipt.items())
    except Exception:
        return 'rejected'
    try:
        with closing(sqlite3.connect(uri + '?mode=ro', uri=True)) as db:
            db.execute('BEGIN')
            require(reference(db, key, config) == receipt)
    except Exception:
        return 'unverified'
    return result.get('reason', status)


def run(argv, raw):
    parser = ctl.Parser(allow_abbrev=False)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--lock-sha', required=True)
    parser.add_argument('--cases', required=True)
    parser.add_argument('--apply', action='store_true')
    flags = [a.partition('=')[0] for a in argv if a.startswith('--')]
    require(len(flags) == len(set(flags)))
    args = parser.parse_args(argv)
    require(re.fullmatch(r'(?:[1-9]|10)(?:,(?:[1-9]|10))?', args.cases))
    numbers = list(map(int, args.cases.split(',')))
    require(len(set(numbers)) == len(numbers))
    plan = G._load(raw)
    require(plan['model'] == MODEL and len(plan['cases']) == 10)
    args.db = args.db.resolve(strict=True)
    with closing(sqlite3.connect(args.db.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        frozen = snapshot(db, args, plan, numbers)
    if not args.apply:
        return {n: 'ready' for n in numbers}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {n: pool.submit(execute_case, args, plan, n, frozen[n]) for n in numbers}
        return {n: job.result() for n, job in jobs.items()}


def main(argv=None):
    try:
        statuses = run(sys.argv[1:] if argv is None else argv, sys.stdin.buffer.read())
    except Exception:
        print('{"status":"rejected"}')
        return 1
    print(json.dumps(statuses))
    return int(any(s not in ('ready', 'computed', 'missing_evidence') for s in statuses.values()))


if __name__ == '__main__':
    sys.exit(main())
