"""Publish sealed GT batches separately from stocks, training exports and replay queues."""
import fcntl
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from uuid import UUID

from web import config


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def batch_names():
    root = config.DATA_DIR / 'gt-holdout'
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if not p.name.startswith('.') and p.is_dir())


def batch_dir(name):
    if not re.fullmatch(r'[\w-]{1,80}', name):
        raise ValueError('Invalid holdout batch name')
    return config.DATA_DIR / 'gt-holdout' / name


def membership():
    """The only holdout view used by development. No instruments or labels."""
    return [case for name in batch_names()
            for case in read(batch_dir(name) / 'exclusion.json')['cases']]


def _indexed(doc):
    if doc['sample_usage'] != 'test' or not doc['cases']:
        raise ValueError('Expected a nonempty test batch')
    rows = {r['id']: r for r in doc['cases']}
    if len(rows) != len(doc['cases']) or any(str(UUID(key)) != key for key in rows):
        raise ValueError('Invalid holdout identifiers')
    return rows


def publish(source):
    source = Path(source)
    members, catalog = (read(source / f) for f in ('exclusion.json', 'catalog.json'))
    ids, cards = _indexed(members), _indexed(catalog)
    if members['batch_id'] != catalog['batch_id'] or set(ids) != set(cards):
        raise ValueError('Catalog and frozen membership disagree')
    target = batch_dir(members['batch_id'])
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.publish-') as scratch:
        staging = Path(scratch) / 'batch'
        staging.mkdir()
        manifest = []
        published = []
        for key, m in sorted(ids.items()):
            sha = m['market_sha']
            if not re.fullmatch(r'[0-9a-f]{64}', sha):
                raise ValueError('Missing market digest')
            card = {k: cards[key][k] for k in
                    ('id', 'symbol', 'market', 'cutoff', 'opportunity_group', 'grades', 'notes', 'chart')}
            reference = cards[key].get('reference')
            has_reference = isinstance(reference, dict) and reference.get('source') and card['notes'].get('dl')
            if not all(card[k] for k in ('symbol', 'market', 'cutoff', 'opportunity_group')) or not (
                card['grades'].get('dl') or has_reference
            ):
                raise ValueError('Incomplete test annotation')
            if has_reference:
                card['reference'] = reference
            image = source / card['chart']
            if image.parent.resolve() != source.resolve() or image.is_symlink():
                raise ValueError('Invalid chart path')
            raw = image.read_bytes()
            if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('Invalid chart')
            card['chart'] = key + '.png'
            (staging / card['chart']).write_bytes(raw)
            published.append(card)
            manifest.append({'id': key, 'market_sha': sha})
        if len({r['market_sha'] for r in manifest}) != len(manifest):
            raise ValueError('Repeated frozen input')
        for name, rows in [('catalog', published), ('exclusion', manifest)]:
            payload = dict(batch_id=members['batch_id'], sample_usage='test', cases=rows)
            (staging / (name + '.json')).write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding='utf-8')
        signature = hashlib.sha256()
        for path in sorted(staging.iterdir()):
            signature.update(path.name.encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())
        checksum = signature.hexdigest()
        (staging / 'seal').write_text(checksum)
        with (target.parent / '.publish.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if target.exists():
                if (target / 'seal').read_text() != checksum:
                    raise ValueError('A different version of this batch is already sealed')
                return len(manifest), checksum
            known = membership()
            if any(r['id'] in ids for r in known) or {r['market_sha'] for r in manifest}.intersection(r['market_sha'] for r in known):
                raise ValueError('Batch overlaps an existing holdout')
            os.rename(staging, target)
        return len(manifest), checksum
