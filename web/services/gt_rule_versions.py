"""Run one installed rule version on a saved GT snapshot in an isolated process."""

from contextlib import closing
from datetime import datetime, timezone
from fcntl import LOCK_EX, flock
from hashlib import sha256
from itertools import groupby
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from web.services.gt_inputs import original_evidence
from web.services.gt_rating_display import DIMS
from web.services.gt_replay import validate_frozen_frame

VERSIONS = ('V1', 'V2', 'V3')


def derived_bar_ends(source, basis, *, bars=None):
    dataset = {**source['dataset'], 'bar_time_convention': 'exchange_local_bar_end'}
    if bars is not None:
        dataset['bars'] = bars
    digest = sha256(json.dumps(dataset, ensure_ascii=False, sort_keys=True,
                              separators=(',', ':')).encode()).hexdigest()
    return {**source, 'dataset': dataset, 'sha256': digest, 'historical_source': {
        **source['historical_source'], 'time_label_verification': basis,
        'original_frozen_sha256': source['sha256'],
    }}


def verified_cn_bar_ends(source):
    """Derive a comparison input from a saved full-session A-share cache."""
    dataset = source['dataset']
    historical = source.get('historical_source') or {}
    if (dataset.get('market') != 'cn' or dataset.get('timezone') != 'Asia/Shanghai'
            or dataset.get('bar_time_convention') != 'provider_hourly_timestamp'
            or historical.get('kind') != 'legacy_local_hourly_cache'):
        return source
    from web.services.market_clock import calendar

    ends = ('10:30:00', '11:30:00', '14:00:00', '15:00:00')
    for day, bars in groupby(dataset['bars'], key=lambda bar: bar['time'][:10]):
        if (tuple(bar['time'][11:] for bar in bars) != ends
                or not calendar('cn', int(day[:4])).is_session(day)):
            return source
    return derived_bar_ends(source, 'cn_regular_session_four_end_labels')


def legacy_us_closed_prefix(source, frame):
    """Conservative comparison for a legacy open-aligned NY cache."""
    dataset = source['dataset']
    historical = source.get('historical_source') or {}
    if (dataset.get('market') != 'us' or dataset.get('timezone') != 'America/New_York'
            or dataset.get('bar_time_convention') != 'provider_hourly_timestamp'
            or historical.get('kind') != 'legacy_local_hourly_cache'
            or not any(bar['time'][11:] == '09:30:00' for bar in dataset['bars'])):
        return source
    import pandas as pd
    from web.services.research_quotes import completed_bars

    cutoff = pd.Timestamp(dataset['cutoff']).tz_localize(dataset['timezone'])
    if frame.index[-1] != cutoff.tz_localize(None):
        return source
    try:
        closed = completed_bars(frame, 'us', 'start', now=cutoff)
    except ValueError:
        return source
    # All earlier bars must be anchored to actual sessions. Only the bar
    # opening at the cutoff may be excluded.
    if (not closed.index.equals(frame.index[:-1])
            or pd.Timestamp(closed.attrs['quote_bar_end']) != cutoff):
        return source
    bars = [
        {**original, 'time': str(pd.Timestamp(end).tz_localize(None))}
        for original, end in zip(dataset['bars'][:-1], closed.attrs['closed_bar_times'], strict=True)
    ]
    return derived_bar_ends(source, 'us_legacy_start_inferred_from_session', bars=bars)


def read_snapshot(database, stock_id):
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        return snapshot_from_connection(db, stock_id)


def snapshot_from_connection(db, stock_id):
    """Resolve the frozen rating input within the caller's SQLite snapshot."""
    if str(UUID(stock_id)) != stock_id:
        raise ValueError('样本 ID 格式不正确')
    row = db.execute('SELECT * FROM stocks WHERE id=? AND is_gt_sample=1', (stock_id,)).fetchone()
    if row is None:
        raise LookupError('没有找到 GT 样本')
    stock = dict(row)
    source = original_evidence(stock)
    if (source.get('dataset') or {}).get('period') != '1h' and db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='gt_analysis_inputs' AND type='table'"
    ).fetchone():
        prepared = db.execute(
            '''SELECT evidence_json FROM gt_analysis_inputs
                WHERE stock_id=? AND cutoff=? AND original_sha256 IS ?''',
            (stock_id, stock['kline_end_time'], source.get('sha256')),
        ).fetchone()
        if prepared:
            source = json.loads(prepared['evidence_json'])
    frame, _ = validate_frozen_frame(stock, source)
    return legacy_us_closed_prefix(verified_cn_bar_ends(source), frame)


def run_worker(arguments, payload=None):
    process = subprocess.run(
        [sys.executable, '-I', '-B', *map(str, arguments)], input=payload, capture_output=True,
        text=True, encoding='utf-8', check=True, timeout=90,
    )
    return json.loads(process.stdout)


def installed_spec(root, version):
    if version == 'V3':
        files = [*root.glob('core/**/*.py'), root / 'scripts' / 'version_score_v3.py']
        sources = {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
        fingerprint = sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
        return {'version': 'V3', 'sha256': fingerprint, 'source': 'V3 冻结行情规则计算'}
    return run_worker([
        '-c',
        'import json, sys; sys.path.insert(0, sys.argv[1]); '
        'from web.services.version_scan import version_spec; print(json.dumps(version_spec(sys.argv[2])))',
        root, version,
    ])


def replay(database, app_root, output, stock_id, version, expected_sha=None):
    snapshot = read_snapshot(database, stock_id)
    if expected_sha is not None and snapshot['sha256'] != expected_sha:
        raise ValueError('冻结行情已变更，请核对当前截止时间后再回放')
    app_root = Path(__file__).resolve().parents[2] if version == 'V3' else app_root.resolve()
    spec = installed_spec(app_root, version)
    if version == 'V3':
        worker = [app_root / 'scripts' / 'version_score_v3.py', app_root]
    else:
        engine_root = app_root / 'scan_engine_v1' if version == 'V1' else app_root
        worker = [app_root / 'scripts' / 'version_score.py', engine_root, version]
    payload = json.dumps(snapshot, ensure_ascii=False, allow_nan=False) + '\n'
    if version == 'V3':
        output.mkdir(parents=True, exist_ok=True)
        with (output / '.v3.lock').open('a') as lock:
            flock(lock, LOCK_EX)
            result = run_worker(worker, payload)
    else:
        result = run_worker(worker, payload)
    if 'error' in result:
        if (version == 'V3' and result['error'] == 'invalid frozen hourly input'
                and snapshot['dataset'].get('bar_time_convention') != 'exchange_local_bar_end'):
            raise ValueError('历史小时线尚未证实按交易所收盘时点标记，V3 暂不可回放')
        raise ValueError(result['error'])
    if result.get('notification_eligible') is not False:
        raise ValueError('版本回放必须禁用交易提醒')
    if installed_spec(app_root, version) != spec:
        raise ValueError('回放期间版本源码指纹变化')
    record = {
        'stock_id': stock_id,
        'version': version,
        'version_spec': spec,
        'saved_at': datetime.now(timezone.utc).isoformat(),
        'input': snapshot,
        'result': result,
    }
    if version == 'V3':
        record['inference_mode'] = 'rules'
    serialized = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    folder = output / stock_id / snapshot['sha256'] / version
    folder.mkdir(parents=True, exist_ok=True)
    filename = folder / f'{uuid4().hex}.json'
    with TemporaryDirectory(dir=folder) as pending:
        staged = Path(pending) / 'result.json'
        staged.write_text(serialized, encoding='utf-8')
        os.link(staged, filename)
    return filename


def replay_all(database, root, output, stock_id, input_sha):
    folder = output / stock_id / input_sha
    folder.mkdir(parents=True, exist_ok=True)
    attempts = {}
    with (folder / '.batch.lock').open('a') as lock:
        flock(lock, LOCK_EX)
        for version in VERSIONS:
            try:
                saved = replay(database, root, output, stock_id, version, expected_sha=input_sha)
                attempts[version] = {'record': saved.stem}
            except (LookupError, ValueError, TypeError) as exc:
                attempts[version] = {'error': str(exc)}
            except subprocess.TimeoutExpired:
                attempts[version] = {'error': '回放超时'}
            except (OSError, subprocess.SubprocessError):
                attempts[version] = {'error': '回放进程失败'}
        with TemporaryDirectory(dir=folder) as pending:
            staged = Path(pending) / 'batch.json'
            staged.write_text(json.dumps(attempts, ensure_ascii=False), encoding='utf-8')
            staged.replace(folder / 'last_batch_code_only.json')
    return attempts


def display_card(record):
    result = record['result']
    card = dict(result.get('card') or result.get('components') or {})
    dataset = record['input']['dataset']
    card.update(symbol=dataset['symbol'], market=dataset['market'])
    if record['version'] == 'V3':
        review = result.get('release_review') or {}
        context = (result.get('contour_evidence') or {}).get('context_review') or {}
        for dim in DIMS:
            key = dim + '_result'
            grade = result['grades'].get(dim + '_grade')
            if not grade:
                continue
            item = dict(card.get(key) or {})
            item.update(score=grade, pending=grade == '待定')
            if dim == 'sf' and review.get('selected'):
                item['reasoning'] = [*item.get('reasoning', []),
                                     f"释放候选 {review['selected']} · {review['status']}"]
            if dim == 'lk' and context.get('contour'):
                contour = {'ordinary_or_rough': '轮廓普通或不匀',
                           'exceptionally_even': '轮廓工整', 'unclear': '轮廓待核'}
                item['reasoning'] = [*item.get('reasoning', []), contour[context['contour']]]
            card[key] = item
        direction = {'long': '看多', 'short': '看空'}.get(result.get('direction'), '方向待定')
        card['conclusion_lines'] = [direction + ' · ' + ' / '.join(
            dim.upper() + (result['grades'].get(dim + '_grade') or '待定') for dim in DIMS)]
    return card


def latest_results(output, stock_id, input_sha):
    folder = output / stock_id / input_sha
    batches = [folder / 'last_batch.json', folder / 'last_batch_code_only.json']
    versions = {}
    for version in VERSIONS:
        paths = sorted((folder / version).glob('*.json'),
                       key=lambda p: p.stat().st_mtime_ns, reverse=True)
        path = record = None
        if paths:
            path = paths[0]
            record = json.loads(path.read_bytes())
        batch = max((p for p in batches if p.is_file()),
                    key=lambda p: p.stat().st_mtime_ns, default=None)
        error = json.loads(batch.read_bytes()).get(version, {}).get('error') if batch else None
        if error and (path is None or batch.stat().st_mtime_ns > path.stat().st_mtime_ns):
            versions[version] = {'error': error}
        elif path:
            versions[version] = {
                'record': path.stem, 'grades': record['result']['grades'],
                'score_card': display_card(record),
            }
    return versions


def history(output, stock_id, input_sha, limit=20):
    folder = output / stock_id / input_sha
    files = [path for version in ('V1', 'V2', 'V3') for path in (folder / version).glob('*.json')]
    files.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
    return [json.loads(path.read_bytes()) for path in files[:limit]]
