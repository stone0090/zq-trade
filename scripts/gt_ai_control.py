"""Offline GT controller. Hash stdout verbatim for --lock-sha."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from uuid import UUID

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import gt_blind_pilot as G
from web.services import gt_ai_labels as C

_EXCLUSION_SHA = '1b3ab118b747d64e2a210f9df628a81e10946774c671be7e7733ba0fd639ccba'
_MARKETS = {'cn': ('CN', 'Asia/Shanghai'), 'hk': ('HK', 'Asia/Hong_Kong'),
            'us': ('US', 'America/New_York')}


def require(ok):
    if not ok:
        raise ValueError('invalid control input')


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def exclusions(root):
    dirs = sorted(p for p in root.iterdir() if p.is_dir())
    require(len(dirs) == 4)
    files = [(p.name, (p / 'exclusion.json').read_bytes()) for p in dirs]
    require(sha(b''.join(raw for _, raw in files)) == _EXCLUSION_SHA)
    rows = []
    for name, raw in files:
        batch = G._load(raw)
        require(batch['batch_id'] == name and batch['sample_usage'] == 'test')
        require(isinstance(batch['cases'], list) and batch['cases'])
        rows.extend(batch['cases'])
    require(len(rows) == 93)
    require(all(str(UUID(r['id'])) == r['id'] and re.fullmatch('[0-9a-f]{64}', r['market_sha'])
                for r in rows))
    for key in ('id', 'market_sha'):
        require(len({r[key] for r in rows}) == len(rows))
    return rows


def prepare(db, plan, holdout, *, read_config=None):
    require(plan.keys() == {'version', 'model', 'cases'})
    require(all(isinstance(plan[k], str) and plan[k].strip() for k in ('version', 'model')))
    cases = plan['cases']
    require(isinstance(cases, list) and 1 <= len(cases) <= 10)
    config = dict(model=plan['model'], prompt_version='gt-blind-p2',
                  prompt_sha=G._PROMPT_SHA, rules_sha=G._MANIFEST_SHA)
    if read_config and read_config['prompt_version'] == 'gt-blind-p1':
        require(plan['model'] == read_config['model'])
        config = {k: read_config[k] for k in config}
    packets, hashes = [], []
    ids, markets, prefixes = set(), set(), set()
    for case in cases:
        require(case.keys() == {'stock_id', 'entry'})
        sid, entry = case['stock_id'], case['entry']
        require(entry.keys() == {'input_sha', 'entry_sha', 'bar_number', 'time', 'direction'})
        require(sid not in ids and not markets.intersection((entry['input_sha'], entry['entry_sha'])))
        ids.add(sid)
        markets.update((entry['input_sha'], entry['entry_sha']))
        packet = C.blind_packet(db, sid, entry, holdout=holdout)
        market, zone = _MARKETS[packet['market']]
        require(packet['period'] == '1h' and packet['timezone'] == zone)
        packet['market'] = market
        prefix = sha(encode([market, packet['bars']]))
        require(prefix not in prefixes)
        prefixes.add(prefix)
        raw = encode(packet)
        anchors = dict(packet_sha=sha(raw), count=entry['bar_number'], end_time=entry['time'],
                       direction=entry['direction'], market=market, timezone=zone, period='1h')
        rendered = G.render(raw, **anchors).encode()
        packets.append((raw, anchors, rendered))
        hashes.append(dict(packet_sha=anchors['packet_sha'], render_sha=sha(rendered)))
    lock = encode(dict(plan=plan, **config, exclusion_sha=_EXCLUSION_SHA, cases=hashes))
    return lock, packets, config


def execute(db, args, plan, holdout):
    db.execute('BEGIN IMMEDIATE' if args.apply else 'BEGIN')
    version = plan['version']
    registered = next((v for v in C.list_versions(db) if v['version'] == version), None)
    lock, packets, config = prepare(db, plan, holdout, read_config=registered if args.read else None)
    if registered:
        require(config.items() <= registered.items())
    if args.case is None:
        return lock
    require(sha(lock) == args.lock_sha and 1 <= args.case <= len(packets))
    raw, anchors, rendered = packets[args.case - 1]
    key = dict(**plan['cases'][args.case - 1], version=version, holdout=holdout)
    if args.read:
        return encode(C.read_reference(db, **key))
    if args.answer is None:
        return rendered
    require(args.packet_sha == anchors['packet_sha'])
    result = G.validate(raw, args.answer.read_bytes(), **anchors)
    C.validate_result(result['grades'], result['evidence'], anchors['count'])
    if not args.apply:
        return encode(dict(dry_run=True, **result))
    C.migrate(db)
    if not registered:
        C.register_version(db, version, **config)
    C.record_attempt(db, **key, **result)
    ref = C.read_reference(db, **key)
    status = 'missing_evidence' if '证据不足' in result['grades'].values() else 'computed'
    require(ref['status'] == status and config.items() <= ref['config'].items())
    require(all(ref[k] == key[k] for k in ('version', 'stock_id', 'entry')))
    require(all(ref[k] == v for k, v in result.items()))
    return encode(ref)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('invalid arguments')


def run(argv):
    parser = Parser(allow_abbrev=False, description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--holdout', type=Path)
    parser.add_argument('--case', type=int)
    parser.add_argument('--lock-sha')
    parser.add_argument('--packet-sha')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--answer', type=Path, help='raw G answer JSON, requires --packet-sha')
    mode.add_argument('--read', action='store_true')
    parser.add_argument('--apply', action='store_true')
    argv = sys.argv[1:] if argv is None else argv
    flags = [arg.partition("=")[0] for arg in argv if arg.startswith("--")]
    require(len(flags) == len(set(flags)))
    args = parser.parse_args(argv)
    require((args.case is None) == (args.lock_sha is None))
    require((args.answer is None) == (args.packet_sha is None))
    require(not args.apply or args.answer is not None)
    require(args.case is not None or (not args.read and args.answer is None))
    path = args.db.resolve(strict=True)
    holdout = exclusions(args.holdout or path.parent / 'gt-holdout')
    plan = G._load(args.plan.read_bytes())
    uri = path.as_uri() + ('?mode=rw' if args.apply else '?mode=ro')
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        return execute(db, args, plan, holdout)


def main(argv=None):
    try:
        sys.stdout.buffer.write(run(argv))
        return 0
    except Exception:
        print('GT control rejected request', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
