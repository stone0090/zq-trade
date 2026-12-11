"""Serve observable scoring facts without changing the saved prediction."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
from threading import Lock

_lock = Lock()


def _path(root, snapshot, rating):
    version = [rating['sf_observation'], 3] if 'sf_observation' in rating else [2]
    if 'ty_observation' in rating:
        version = [rating.get('sf_observation'), rating['ty_observation'], rating.get('ty_reason'), 4]
    if 'dn_reason' in rating:
        version.append(rating['dn_reason'])
    content = json.dumps([snapshot['sha256'], rating['release'], rating['prediction'], *version],
                         sort_keys=True, ensure_ascii=False).encode()
    return Path(root) / 'gt-rating-basis' / (hashlib.sha256(content).hexdigest() + '.json')


# Order is part of the saved-basis contract: the first truthy field wins.
# Each spec declares the validator, its input scope, and any extra arguments.
_SPECIAL_BASIS_SPECS = (
    ('adjudication', 'approved_dl_basis', None, ()),
    ('dl_boundary', 'dl_release_basis', 'dataset', ()),
    ('joint_platform', 'joint_platform_basis', 'dataset', ()),
    ('reentered_parent', 'reentered_parent_basis', 'dataset', ()),
    ('reselected_platform', 'reselected_platform_basis', 'dataset', ()),
    ('platform_recovery', 'platform_recovery_basis', 'dataset', ()),
    ('platform_prelaunch', 'platform_prelaunch_basis', 'dataset', ()),
    ('platform_short_window', 'platform_short_window_basis', 'dataset', ()),
    ('sf_prelaunch_rebounds', 'sf_prelaunch_rebounds_basis', 'dataset', ('sf_observation',)),
)


def _special_basis(spec, snapshot, prediction, value, observations):
    from web.services import gt_rating_display
    _, validator, scope, extras = spec
    source = snapshot if scope is None else snapshot[scope]
    return getattr(gt_rating_display, validator)(
        source, prediction, *(observations[key] for key in extras), value)


def saved(root, snapshot, rating):
    for spec in _SPECIAL_BASIS_SPECS:
        key = spec[0]
        if rating.get(key):
            return _special_basis(spec, snapshot, rating['prediction'], rating[key], rating)
    path = _path(root, snapshot, rating)
    return json.loads(path.read_bytes()) if path.is_file() else None


def replay(root, snapshot, rating, *, runtime_input=None):
    with _lock:
        prior = saved(root, snapshot, rating)
        if prior is not None:
            return prior
        from web.services.gt_rating_display import entry, market_digest
        expected = rating['prediction']
        dataset = snapshot['dataset']
        entry(dataset, expected)
        if runtime_input is not None:
            at = expected['bar']
            dataset = runtime_input
            prefix = {**dataset, 'bars':dataset['bars'][:at+1], 'cutoff':dataset['bars'][at]['time']}
            expected = {**expected, 'entry_sha':market_digest(prefix)}
        env = {**os.environ, 'OMP_NUM_THREADS':'1', 'OPENBLAS_NUM_THREADS':'1'}
        worker = Path(__file__).with_name('gt_rating_basis_worker.py')
        run = subprocess.run([sys.executable, '-I', '-B', str(worker), rating['release']],
                             input=json.dumps(dataset, allow_nan=False) + '\n',
                             text=True, capture_output=True, timeout=1200, env=env, check=True)
        replayed = json.loads(run.stdout)
        receipt = replayed['receipt']
        if (receipt['release'] != rating['release'] or receipt['input_sha'] != market_digest(dataset)
                or receipt['prediction'] != expected
                or ('sf_observation' in rating and receipt.get('sf_observation') != rating['sf_observation'])
                or ('ty_observation' in rating and receipt.get('ty_observation') != rating['ty_observation'])
                or receipt.get('dn_reason') != rating.get('dn_reason')):
            raise ValueError('判据回放输出与已保存评级不一致')
        result = {key: replayed.get(key,{}) for key in ('lines','marks')}
        path = _path(root, snapshot, rating)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False, mode='w', encoding='utf-8') as file:
            temp = Path(file.name)
            json.dump(result, file, ensure_ascii=False, allow_nan=False)
        try:
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
        return result
