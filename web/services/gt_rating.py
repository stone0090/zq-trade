"""Current frozen GT ratings. Historical score cards and human labels stay independent."""
from contextlib import closing, nullcontext
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

from scripts.gt_rating_dn import RELEASE_SHA
from web.services.gt_rule_versions import DIMS, read_snapshot

WORKER = Path(__file__).resolve().parents[2] / 'scripts/gt_rating_dn.py'


def install(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_current_ratings (
        stock_id TEXT NOT NULL REFERENCES stocks(id) ON DELETE CASCADE,
        release TEXT NOT NULL, input_sha TEXT NOT NULL, source_sha TEXT NOT NULL,
        cutoff TEXT NOT NULL, result_json TEXT NOT NULL,
        PRIMARY KEY (stock_id,release,input_sha))''')
    # Bind each row to the current original or prepared evidence, including changes at the same cutoff.
    fields = ', '.join(f"json_extract(r.result_json,'$.grades.{dim}_grade') AS {dim}_grade" for dim in DIMS)
    conn.execute(f"""CREATE VIEW IF NOT EXISTS gt_rating_library AS
        SELECT s.id,s.symbol,s.symbol_name,s.market,s.end_date,s.status,s.created_at,s.updated_at,
               s.analyzed_at,s.kline_end_time,s.is_gt_sample,s.sample_purpose,
               {fields},json_extract(r.result_json,'$.score_card') AS score_card_json,
               json_extract(r.result_json,'$.score_card.conclusion_lines[0]') AS conclusion,
               NULL AS position_size
        FROM stocks s LEFT JOIN gt_analysis_inputs p ON p.stock_id=s.id AND p.cutoff=s.kline_end_time
           AND p.original_sha256 IS json_extract(s.score_card_json,'$.input_evidence.sha256')
        LEFT JOIN gt_current_ratings r ON r.stock_id=s.id AND r.release='{RELEASE_SHA}'
           AND r.cutoff=s.kline_end_time AND r.source_sha=CASE
             WHEN json_extract(s.score_card_json,'$.input_evidence.dataset.period')='1h'
             THEN json_extract(s.score_card_json,'$.input_evidence.sha256')
             ELSE json_extract(p.evidence_json,'$.sha256') END""")


def saved(database, stock_id, input_sha):
    with closing(sqlite3.connect(database)) as conn:
        row = conn.execute('SELECT result_json FROM gt_current_ratings WHERE stock_id=? AND release=? AND input_sha=?',
                           (stock_id, RELEASE_SHA, input_sha)).fetchone()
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
    from web.services.gt_rating_display import approved_dl_basis, entry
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
    if reply.get('adjudication'):
        approved_dl_basis(snapshot, pred, reply['adjudication'])
        result['adjudication'] = reply['adjudication']
    boundary = reply.get('dl_boundary')
    if boundary and boundary.get('previous_balance'):
        from web.services.gt_rating_display import dl_release_basis
        dl_release_basis(ds, pred, boundary)
        result['dl_boundary'] = boundary
    if reply.get('joint_platform'):
        from web.services.gt_rating_display import joint_platform_basis
        joint_platform_basis(ds, pred, reply['joint_platform'])
        result['joint_platform'] = reply['joint_platform']
    if reply.get('reentered_parent'):
        from web.services.gt_rating_display import reentered_parent_basis
        reentered_parent_basis(ds, pred, reply['reentered_parent'])
        result['reentered_parent'] = reply['reentered_parent']
    if reply.get('reselected_platform'):
        from web.services.gt_rating_display import reselected_platform_basis
        reselected_platform_basis(ds, pred, reply['reselected_platform'])
        result['reselected_platform'] = reply['reselected_platform']
    recovery = reply.get('platform_recovery')
    if recovery is None and (reply.get('basis') or {}).get('pt_recovery'):
        recovery = {**reply['basis']['pt_recovery'], 'span': reply['pt_window']}
    if recovery is not None:
        from web.services.gt_rating_display import platform_recovery_basis
        platform_recovery_basis(ds, pred, recovery)
        result['platform_recovery'] = recovery
    prelaunch = reply.get('platform_prelaunch') or (reply.get('basis') or {}).get('pt_prelaunch')
    if prelaunch:
        from web.services.gt_rating_display import platform_prelaunch_basis
        platform_prelaunch_basis(ds, pred, prelaunch)
        result['platform_prelaunch'] = prelaunch
    short_window = reply.get('platform_short_window') or (reply.get('basis') or {}).get('pt_short_window')
    if short_window:
        from web.services.gt_rating_display import platform_short_window_basis
        platform_short_window_basis(ds, pred, short_window)
        result['platform_short_window'] = short_window
    rebounds = reply.get('sf_prelaunch_rebounds') or reply.get('sf_basis')
    if rebounds and rebounds.get('prelaunch_range_rebounds'):
        from web.services.gt_rating_display import sf_prelaunch_rebounds_basis
        sf_prelaunch_rebounds_basis(ds, pred, observation, rebounds)
        result['sf_prelaunch_rebounds'] = rebounds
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
    previous = saved(database, stock_id, snapshot['sha256'])
    result = evaluate(snapshot)
    if previous and previous.get('adjudication') and all(
            previous['prediction'][key] == result['prediction'][key] for key in ('bar', 'direction', 'entry_sha')):
        result = {**previous, 'input_sha': snapshot['sha256']}
    return record(database, stock_id, snapshot, result)


def holdout_results(data_dir, batch, *, release=RELEASE_SHA):
    """Display only previously sealed predictions matching the batch's frozen market."""
    file = Path(data_dir) / 'gt_rating_results' / release / (batch + '.json')
    if not file.is_file():
        return {}
    rows = json.loads(file.read_bytes())
    members = json.loads((Path(data_dir) / 'gt-holdout' / batch / 'exclusion.json').read_bytes())['cases']
    return {m['id']: rows[m['id']]['prediction'] for m in members
            if m['id'] in rows and rows[m['id']]['input_sha'] == m['market_sha']}
