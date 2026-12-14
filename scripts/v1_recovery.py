"""Seal the V1 library and restore it offline, without running a rating worker."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
from uuid import UUID

from scripts.backup import digest, verify_backup
from scripts.verify_rating_parity import BATCH_COUNTS, load_rows, sealed_batch, unique_json
from web.services import gt_rating
from web.services.export import _write_labels_csv
from web.services.gt_rating_display import entry_context, market_digest
from web.services.gt_rule_versions import DIMS, snapshot_from_connection

ROOT = Path(__file__).resolve().parents[1]
TAG = 'zq-v1-baseline-20261214'
COMMIT = '1b102c17faa942ba3258075f3d2ead5c351e3390'
RELEASE_SHA = 'ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf'
RESULTS = Path('gt_rating_results') / RELEASE_SHA
TABLES = ('labels', 'label_revision_history', 'gt_annotation_reviews', 'gt_context_reviews',
          'gt_context_review_history', 'gt_cutoff_revision_history', 'stock_market_time_revisions')
DB = 'zqtrade.db'
CSV = 'labeled_cases.csv'
MANIFEST = 'manifest.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def provenance():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()

    ref = 'refs/tags/' + TAG
    require(git('rev-parse', ref + '^{commit}') == COMMIT, 'V1 tag mismatch')
    require(gt_rating.RELEASE_SHA == RELEASE_SHA, 'Installed release mismatch')
    files = ('requirements.lock.txt', 'requirements.txt', 'web/templates/gt_test_six_review_v3.jinja')
    paths = ('core', 'web', 'scripts/*rating*.py', 'scripts/*score*.py', *files)
    git('diff', '--exit-code', '--quiet', COMMIT, '--', *paths)
    require(not git('ls-files', '--others', '--exclude-standard', '--', *paths), 'Untracked V1 code')
    return dict(tag=TAG, commit=COMMIT, tree=git('rev-parse', COMMIT + '^{tree}'),
                python=platform.python_version(), sha256={p: digest(ROOT / p) for p in files})


def safe(path):
    path = Path(path).absolute()
    require('..' not in path.parts and path.resolve() == path, f'Unsafe path: {path}')
    return path


def regular(path):
    info = safe(path).lstat()
    require(path.is_file() and info.st_nlink == 1, f'Expected independent file: {path}')
    return path


@contextmanager
def destination(source, target, *, creating=False):
    source, target = safe(source), safe(target)
    require(source.is_dir(), 'Invalid source directory')
    if creating:
        backups = safe(source / 'backups')
        require(backups.is_dir() and target.parent == backups, 'Expected new directory under source backups')
    else:
        require(not target.is_relative_to(source) and not source.is_relative_to(target),
                'Nested restore directories')
    mask = os.umask(0o077)
    try:
        target.mkdir(mode=0o700)
        try:
            yield source, target
        except BaseException:
            shutil.rmtree(target)
            raise
    finally:
        os.umask(mask)


def inventory(root):
    require(not os.path.lexists(root / 'gt-holdout-label-revisions.sqlite3'),
            'Holdout label revisions require a newer backup format')
    paths = []
    holdout = safe(root / 'gt-holdout')
    batches = BATCH_COUNTS.keys() - {'sqlite'}
    entries = {p.name for p in holdout.iterdir()
               if not (p.name.startswith('.') and p.name.endswith('.lock') and p.is_file() and not p.is_symlink())}
    require(entries == batches, 'Unexpected holdout batches')
    for batch in sorted(batches):
        directory = safe(holdout / batch)
        for path in directory.iterdir():
            if path.name not in {"catalog.json", "exclusion.json", "seal"}:
                require(path.suffix == ".png" and str(UUID(path.stem)) == path.stem,
                        f"Unexpected holdout file: {path}")
            paths.append(path)
        for folder in (root / RESULTS, root / RESULTS / 'presentation-inputs'):
            paths.append(folder / (batch + '.json'))
    return {p.relative_to(root).as_posix(): digest(regular(p)) for p in sorted(paths)}


def copy_files(source, target, files):
    for name in files:
        output = target / name
        output.parent.mkdir(parents=True, exist_ok=True)
        with regular(source / name).open('rb') as src, output.open('xb') as dst:
            shutil.copyfileobj(src, dst)


def sample(ident, batch, snapshot, result):
    ds, pred = snapshot['dataset'], result['prediction']
    require(ds['period'] == '1h' and ds['cutoff'] and result['release'] == RELEASE_SHA
            and market_digest(ds) == snapshot['sha256']
            and isinstance(pred['grades'], dict) and pred['grades'].keys() == set(DIMS)
            and isinstance(pred['group'], str),
            f'Invalid frozen rating: {ident}')
    if batch == 'sqlite':
        require(result.get('record') == pred['entry_sha'], f'Entry record mismatch: {ident}')
        for dim in DIMS:
            grade = result['grades'].get(dim + '_grade', object())
            score = result['score_card'].get(dim + '_result', {}).get('score', object())
            require(grade == score == pred['grades'][dim], f'Grade projection mismatch: {ident} {dim}')
    else:
        require(result.get('input_sha') == snapshot['sha256'], f'Input mismatch: {ident}')
    return dict(id=ident, batch=batch, cutoff=ds['cutoff'], period=ds['period'],
                input_sha=snapshot['sha256'], entry_context=entry_context(snapshot, pred),
                result_sha256=market_digest(result), prediction_sha256=market_digest(pred))


def library(db):
    require(gt_rating.active_view_release(db) == RELEASE_SHA, 'View release mismatch')
    ids = [r[0] for r in db.execute('SELECT id FROM stocks WHERE is_gt_sample=1 ORDER BY id')]
    labels = [r[0] for r in db.execute('SELECT stock_id FROM labels ORDER BY stock_id')]
    rows = load_rows(db, RELEASE_SHA)
    require(len(set(ids)) == len(ids) == BATCH_COUNTS['sqlite']
            and ids == labels == [r['stock_id'] for r in rows], 'GT membership mismatch')
    cases = []
    for row in rows:
        ident = row['stock_id']
        snapshot = snapshot_from_connection(db, ident)
        original = (snapshot.get('historical_source') or {}).get('original_frozen_sha256')
        require(row['input_sha'] == snapshot['sha256'] and row['source_sha'] == (original or snapshot['sha256'])
                and row['cutoff'] == snapshot['dataset']['cutoff'], f'Stale rating: {ident}')
        case = sample(ident, 'sqlite', snapshot, unique_json(row['result_json']))
        case['source_sha'] = row['source_sha']
        cases.append(case)
    return cases


def holdouts(root, seen):
    cases = []
    for batch, count in BATCH_COUNTS.items():
        if batch == 'sqlite':
            continue
        folder = root / 'gt-holdout' / batch
        members, cards = sealed_batch(folder, batch)
        predictions, inputs = gt_rating.load_holdout_batch(root, batch, RELEASE_SHA)
        results = unique_json((root / RESULTS / (batch + '.json')).read_bytes())
        require(len(cards) == count and not seen.intersection(cards)
                and members.keys() == cards.keys() == predictions.keys() == inputs.keys() == results.keys(),
                f'Invalid batch membership: {batch}')
        seen.update(cards)
        expected = {'catalog.json', 'exclusion.json', 'seal'} | {i + '.png' for i in cards}
        require({p.name for p in folder.iterdir()} == expected, f'Invalid files: {batch}')
        for ident, card in sorted(cards.items()):
            ds = inputs[ident]['dataset']
            require(str(UUID(ident)) == ident and card['chart'] == ident + '.png'
                    and all(card[k] == ds[k] for k in ('symbol', 'market', 'cutoff')),
                    f'Catalog mismatch: {ident}')
            with (folder / card['chart']).open('rb') as image:
                require(image.read(8) == b'\x89PNG\r\n\x1a\n', f'Invalid PNG: {ident}')
            cases.append(sample(ident, batch, inputs[ident], results[ident]))
    return cases


def readonly(path):
    return closing(sqlite3.connect(regular(path).as_uri() + '?mode=ro', uri=True))


def summary(root):
    def group(cases):
        return dict(count=len(cases), sha256=market_digest(cases), samples=cases)

    tables = {}
    with readonly(root / DB) as db:
        db.row_factory = sqlite3.Row
        require(db.execute('PRAGMA journal_mode').fetchone()[0] == 'delete', 'Expected DELETE journal')
        main = library(db)
        for table in TABLES:
            hashes = sorted(market_digest(dict(row)) for row in db.execute(f'SELECT * FROM {table}'))
            tables[table] = dict(count=len(hashes), sha256=market_digest(hashes))
    blind = holdouts(root, {case['id'] for case in main})
    return dict(release=RELEASE_SHA, sqlite=group(main), holdout=group(blind), tables=tables,
                historical_ai=dict(source='labels', model='unknown', skill='unknown'))


def create(source, output):
    with destination(source, output, creating=True) as (source, output):
        code = provenance()
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = source / (DB + suffix)
            if os.path.lexists(sidecar):
                regular(sidecar)
        with readonly(source / DB) as db:
            files = inventory(source)
            with closing(sqlite3.connect(output / DB)) as replica:
                db.backup(replica)
                replica.execute('PRAGMA journal_mode=DELETE').fetchone()
                replica.row_factory = sqlite3.Row
                _write_labels_csv(replica, output / CSV)
            copy_files(source, output, files)
            require(files == inventory(source), 'Source changed during backup')
        files.update({name: digest(output / name) for name in (DB, CSV)})
        manifest = dict(schema_version=1, created_at=datetime.now(timezone.utc).isoformat(),
                        charts_scope='holdout_only', charts={}, missing_charts=[], files=files,
                        code=code, business=summary(output))
        path = output / MANIFEST
        path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2), encoding='utf-8')
        verify_backup(output)
        return digest(path)


def restore(snapshot, target, sha256):
    snapshot = safe(snapshot)
    path = regular(snapshot / MANIFEST)
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha256.lower(), 'Manifest SHA mismatch')
    manifest = unique_json(raw)
    with destination(snapshot, target) as (snapshot, target):
        # Derive all copy paths locally. Never join an untrusted manifest key.
        files = inventory(snapshot)
        files.update({name: digest(regular(snapshot / name)) for name in (DB, CSV)})
        allowed = {snapshot / name for name in (*files, MANIFEST)}
        allowed.update(parent for path in list(allowed) for parent in path.parents if parent.is_relative_to(snapshot))
        require(all(p in allowed and not p.is_symlink() for p in snapshot.rglob("*")),
                "Unexpected snapshot path")
        require(files == manifest['files'] and manifest['code'] == provenance(), 'Snapshot mismatch')
        require(not manifest['charts'] and manifest['schema_version'] == 1, 'Unexpected backup format')
        copy_files(snapshot, target, files)
        (target / MANIFEST).write_bytes(raw)
        require(digest(target / MANIFEST) == sha256.lower(), 'Manifest changed')
        verify_backup(target)
        require(summary(target) == manifest['business'], 'Business summary mismatch')
        return sha256.lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    seal = commands.add_parser('create')
    seal.add_argument('source_data')
    seal.add_argument('output')
    recover = commands.add_parser('restore')
    recover.add_argument('snapshot')
    recover.add_argument('target')
    recover.add_argument('--sha256', required=True)
    args = parser.parse_args()
    if args.action == 'create':
        print(create(args.source_data, args.output))
    else:
        print(restore(args.snapshot, args.target, args.sha256))


if __name__ == '__main__':
    main()
