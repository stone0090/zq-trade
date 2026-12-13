"""Current frozen GT ratings. Historical score cards and human labels stay independent."""
from contextlib import closing, nullcontext
import json
import logging
import re
from pathlib import Path
import sqlite3
import subprocess
import sys

from core.rating_engine.config import RELEASE_SHA
from web.services.gt_rule_versions import DIMS, read_snapshot
from web.services.gt_rating_basis import _SPECIAL_BASIS_SPECS, _special_basis
from web.services.gt_rating_display import entry, market_digest

WORKER = Path(__file__).resolve().parents[2] / 'scripts/gt_rating_dn.py'
logger = logging.getLogger(__name__)


def install(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_current_ratings (
        stock_id TEXT NOT NULL REFERENCES stocks(id) ON DELETE CASCADE,
        release TEXT NOT NULL, input_sha TEXT NOT NULL, source_sha TEXT NOT NULL,
        cutoff TEXT NOT NULL, result_json TEXT NOT NULL,
        PRIMARY KEY (stock_id,release,input_sha))''')
    # IF NOT EXISTS also preserves a binding created by a concurrent initializer.
    if current_view_sql(conn) is None:
        conn.execute(view_sql(RELEASE_SHA).replace('CREATE VIEW ', 'CREATE VIEW IF NOT EXISTS ', 1))
    release = active_view_release(conn)
    if release != RELEASE_SHA:
        logger.warning('Existing GT rating view binding %s differs from installed release %s',
                       release, RELEASE_SHA)


_INPUT_JOINS = """FROM stocks s LEFT JOIN gt_analysis_inputs p ON p.stock_id=s.id AND p.cutoff=s.kline_end_time
           AND p.original_sha256 IS json_extract(s.score_card_json,'$.input_evidence.sha256')
        LEFT JOIN gt_current_ratings r ON r.stock_id=s.id AND r.release={release}
           AND r.cutoff=s.kline_end_time AND r.source_sha=CASE
             WHEN json_extract(s.score_card_json,'$.input_evidence.dataset.period')='1h'
             THEN json_extract(s.score_card_json,'$.input_evidence.sha256')
             ELSE json_extract(p.evidence_json,'$.sha256') END"""


def view_sql(release):
    if not re.fullmatch(r'[0-9a-f]{64}', release):
        raise ValueError('Invalid rating release SHA')
    # Bind each row to the current original or prepared evidence, including changes at the same cutoff.
    fields = ', '.join(f"json_extract(r.result_json,'$.grades.{dim}_grade') AS {dim}_grade" for dim in DIMS)
    return f"""CREATE VIEW gt_rating_library AS
        SELECT s.id,s.symbol,s.symbol_name,s.market,s.end_date,s.status,s.created_at,s.updated_at,
               s.analyzed_at,s.kline_end_time,s.is_gt_sample,s.sample_purpose,
               {fields},json_extract(r.result_json,'$.score_card') AS score_card_json,
               json_extract(r.result_json,'$.score_card.conclusion_lines[0]') AS conclusion,
               NULL AS position_size
        {_INPUT_JOINS.format(release=repr(release))}"""


def current_view_sql(conn):
    row = conn.execute("SELECT sql FROM sqlite_schema WHERE type='view' AND name='gt_rating_library'").fetchone()
    return row[0] if row else None


def active_view_release(conn):
    sql = current_view_sql(conn) or ''
    match = re.search(r"\br\.release\s*=\s*'([0-9a-f]{64})'", sql)
    return match[1] if match else None


def switch_view(conn, release):
    sql = view_sql(release)
    conn.execute('SAVEPOINT gt_rating_view')
    try:
        if current_view_sql(conn) != sql:
            conn.execute('DROP VIEW IF EXISTS gt_rating_library')
            conn.execute(sql)
    except Exception:
        conn.execute('ROLLBACK TO gt_rating_view')
        raise
    finally:
        conn.execute('RELEASE gt_rating_view')


def saved(database, stock_id, input_sha, *, release=None):
    with closing(sqlite3.connect(database)) as conn:
        conn.execute('BEGIN')
        if release is None:
            release = active_view_release(conn)
        row = conn.execute('SELECT result_json FROM gt_current_ratings WHERE stock_id=? AND release=? AND input_sha=?',
                           (stock_id, release, input_sha)).fetchone()
    return json.loads(row[0]) if row else None


def evaluate(snapshot):
    run = subprocess.run([sys.executable, '-I', '-B', str(WORKER)],
                         input=json.dumps(snapshot['dataset'], allow_nan=False) + '\n',
                         text=True, capture_output=True, timeout=1200)
    if run.returncode:
        import logging
        logging.getLogger(__name__).error('GT rating worker failed: %s', run.stderr[-1600:])
        raise ValueError('默认评级计算失败，请检查发布依赖和冻结行情')
    return json.loads(run.stdout)


def _recovery(reply):
    recovery = reply.get('platform_recovery')
    if recovery is None and (reply.get('basis') or {}).get('pt_recovery'):
        recovery = {**reply['basis']['pt_recovery'], 'span': reply['pt_window']}
    return recovery


# Extraction and admission rules differ from saved()'s first-truthy lookup.
_SPECIAL_REPLY_RULES = {
    'dl_boundary': (lambda reply: reply.get('dl_boundary'),
                    lambda value: value and value.get('previous_balance')),
    'platform_recovery': (_recovery, lambda value: value is not None),
    'platform_prelaunch': (lambda reply: reply.get('platform_prelaunch') or
                          (reply.get('basis') or {}).get('pt_prelaunch'), bool),
    'platform_short_window': (lambda reply: reply.get('platform_short_window') or
                             (reply.get('basis') or {}).get('pt_short_window'), bool),
    'sf_prelaunch_rebounds': (lambda reply: reply.get('sf_prelaunch_rebounds') or reply.get('sf_basis'),
                             lambda value: value and value.get('prelaunch_range_rebounds')),
}


def _record_special_bases(result, snapshot, pred, observation, reply):
    for spec in _SPECIAL_BASIS_SPECS:
        key = spec[0]
        extract, admitted = _SPECIAL_REPLY_RULES.get(key, (None, bool))
        value = extract(reply) if extract is not None else reply.get(key)
        if admitted(value):
            _special_basis(spec, snapshot, pred, value, {'sf_observation': observation})
            result[key] = value


def record(database, stock_id, snapshot, reply, connection=None):
    if reply.get('error'):
        raise ValueError(reply['error'])
    if reply['release'] != RELEASE_SHA or reply['input_sha'] != snapshot['sha256']:
        raise ValueError('评级发布或行情摘要不一致')
    ds = snapshot['dataset']
    pred = reply['prediction']
    at = pred['bar']
    if not 0 <= at < len(ds['bars']) or pred['direction'] not in ('long', 'short') or set(pred['grades']) != set(DIMS):
        raise ValueError('评级入口或六项输出不完整')
    observation = reply['sf_observation']
    from web.services.gt_rating_display import entry
    entry(ds, observation)
    if observation['direction'] != pred['direction'] or observation['sf'] not in ('1st', '2nd', '3rd', '不适用'):
        raise ValueError('SF 独立观察的方向或档位无效')
    ty = reply['ty_observation']
    from web.services.gt_rating_display import ty_tail
    ty_tail(ds, ty)
    if ty['direction'] != pred['direction']:
        raise ValueError('TY 独立观察的方向无效')
    dn_reason = reply.get('dn_reason')
    if dn_reason:
        from web.services.gt_rating_display import dn_evidence
        dn_evidence(pred, ty, dn_reason)
    stamp = ds['bars'][at]['time']
    from hashlib import sha256
    prefix = {**ds, 'bars': ds['bars'][:at+1], 'cutoff': stamp}
    if sha256(json.dumps(prefix, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest() != pred['entry_sha']:
        raise ValueError('评级前缀不一致')
    side = '做多' if pred['direction'] == 'long' else '做空'
    grades = {dim+'_grade': pred['grades'][dim] for dim in DIMS}
    card = {dim+'_result': {'score': grade} for dim, grade in pred['grades'].items()}
    card.update(analysis_direction=pred['direction'], conclusion_lines=[f"K{at+1} · {stamp} · {side} · {pred['group']}"])
    result = dict(record=pred['entry_sha'], release=RELEASE_SHA, prediction=pred, score_card=card, grades=grades,
                  sf_observation=observation, ty_observation=ty, ty_reason=reply.get('ty_reason'), dn_reason=dn_reason)
    _record_special_bases(result, snapshot, pred, observation, reply)
    source_sha = (snapshot.get('historical_source') or {}).get('original_frozen_sha256') or snapshot['sha256']
    context = nullcontext(connection) if connection is not None else closing(sqlite3.connect(database, timeout=30))
    with context as conn:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('''INSERT INTO gt_current_ratings VALUES (?,?,?,?,?,?)
                        ON CONFLICT(stock_id,release,input_sha) DO UPDATE SET result_json=excluded.result_json''',
                     (stock_id, RELEASE_SHA, snapshot['sha256'], source_sha, ds['cutoff'],
                      json.dumps(result, ensure_ascii=False, allow_nan=False)))
        if connection is None:
            conn.commit()
    return result


def rate(database, stock_id, expected_sha=None):
    snapshot = read_snapshot(database, stock_id)
    if expected_sha and snapshot['sha256'] != expected_sha:
        raise ValueError('冻结行情已变更，请刷新后重新分析')
    previous = saved(database, stock_id, snapshot['sha256'], release=RELEASE_SHA)
    result = evaluate(snapshot)
    if previous and previous.get('adjudication') and all(
            previous['prediction'][key] == result['prediction'][key] for key in ('bar', 'direction', 'entry_sha')):
        result = {**previous, 'input_sha': snapshot['sha256']}
    return record(database, stock_id, snapshot, result)


def _unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('Duplicate key in holdout batch')
    return value


def load_holdout_batch(data_dir, batch, release):
    """Load a complete and verified pair of predictions and frozen inputs."""
    if not re.fullmatch(r'[\w-]{1,80}', batch) or not re.fullmatch(r'[0-9a-f]{64}', release):
        return {}, {}
    data_dir = Path(data_dir)
    root = data_dir / 'gt_rating_results' / release
    filename = batch + '.json'

    def read(path):
        return json.loads(path.read_bytes(), object_pairs_hook=_unique_object)

    try:
        rows = read(root / filename)
        inputs = read(root / 'presentation-inputs' / filename)
        exclusion = read(data_dir / 'gt-holdout' / batch / 'exclusion.json')
        cases = exclusion['cases']
        members = {case['id']: case['market_sha'] for case in cases}
        if (exclusion['batch_id'] != batch or exclusion['sample_usage'] != 'test' or not members
                or len(members) != len(cases) or rows.keys() != members.keys() or inputs.keys() != members.keys()):
            raise ValueError('Holdout membership differs')
        predictions = {}
        for ident, market_sha in members.items():
            row, snapshot = rows[ident], inputs[ident]
            dataset = snapshot['dataset']
            if (row['release'] != release or row['input_sha'] != market_sha
                    or snapshot['sha256'] != market_sha or market_digest(dataset) != market_sha):
                raise ValueError(f'Holdout release or market SHA differs: {ident}')
            prediction = row['prediction']
            entry(dataset, prediction)
            if not isinstance(prediction['grades'], dict) or not isinstance(prediction['group'], str):
                raise ValueError(f'Incomplete holdout prediction: {ident}')
            predictions[ident] = prediction
    except FileNotFoundError:
        return {}, {}
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as exc:
        logger.warning('Invalid GT holdout batch %s/%s: %s', release, batch, exc)
        return {}, {}
    return predictions, inputs


def holdout_results(data_dir, batch, *, release=RELEASE_SHA):
    return load_holdout_batch(data_dir, batch, release)[0]
