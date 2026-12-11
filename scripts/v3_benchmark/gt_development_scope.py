"""Materialize an explicit development or regression manifest before a V5 run."""
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4
from web.services.gt_holdout import membership


def select_rows(manifest, *, mode, receipt_dir, expected_sha, require_sealed=True):
    if mode not in ('development', 'regression'):
        raise ValueError('Expected development or regression')
    encoded = Path(manifest).read_bytes()
    if hashlib.sha256(encoded).hexdigest() != expected_sha:
        raise ValueError('Research manifest has changed')
    rows = json.loads(encoded)
    holdout = membership()
    if require_sealed and not holdout:
        raise ValueError('No sealed holdout membership')
    excluded_ids = {x['id'] for x in holdout}
    excluded_shas = {x['market_sha'] for x in holdout}
    ids = [r['id'] for r in rows]
    if len(set(ids)) != len(rows):
        raise ValueError('Duplicate research sample ID')
    for row in rows:
        if row.get('sample_usage', 'research') != 'research' or row['split'] not in ('development', 'validation'):
            raise ValueError('Invalid research membership')
        if row['id'] in excluded_ids or row['sha'] in excluded_shas:
            raise ValueError('Holdout overlap in research manifest')
    selected = [r for r in rows if mode == 'regression' or r['split'] == 'development']
    evidence = dict(mode=mode, manifest_sha=expected_sha, holdout_count=len(holdout),
                    overlap=0, input_ids=[r['id'] for r in selected],
                    input_shas=[r['sha'] for r in selected])
    directory = Path(receipt_dir)
    directory.mkdir(parents=True, exist_ok=True)
    key = str(uuid4())
    path = directory / (key + '.tmp')
    path.write_text(json.dumps(evidence, ensure_ascii=False, indent=1))
    os.replace(path, directory / (key + '.json'))
    return selected
