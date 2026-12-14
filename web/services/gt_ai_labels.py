"""Training-only AI references. Callers own migration and transaction boundaries."""
from datetime import datetime, timedelta, timezone
import json
from math import isfinite
import re

from web.services.gt_inputs import original_evidence
from web.services.gt_rating_display import DIMS, entry_context, market_digest
from web.services.gt_replay import validate_frozen_frame
from web.services.gt_rule_versions import legacy_us_closed_prefix, verified_cn_bar_ends
from web.services.market_clock import ZONES, calendar

_FIELDS = ('Open', 'High', 'Low', 'Close', 'Volume')
_ENTRY = ('input_sha', 'entry_sha', 'bar_number', 'time', 'direction')
_KEY = ('version', 'stock_id', *_ENTRY)
_WHERE = ' AND '.join(f'{k}=?' for k in _KEY)
_SHA = re.compile('[0-9a-f]{64}')


def migrate(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS gt_ai_versions(
        version TEXT PRIMARY KEY, model TEXT NOT NULL, prompt_version TEXT NOT NULL,
        prompt_sha TEXT NOT NULL, rules_sha TEXT NOT NULL, created_at TEXT NOT NULL
    ) WITHOUT ROWID""")
    conn.execute("""CREATE TABLE IF NOT EXISTS gt_ai_attempts(
        attempt INTEGER PRIMARY KEY, version TEXT NOT NULL REFERENCES gt_ai_versions(version),
        stock_id TEXT NOT NULL, input_sha TEXT NOT NULL, entry_sha TEXT NOT NULL,
        bar_number INTEGER NOT NULL CHECK(bar_number>0), time TEXT NOT NULL,
        direction TEXT NOT NULL CHECK(direction IN ('long','short')),
        status TEXT NOT NULL, grades_json TEXT, evidence_json TEXT, reason TEXT,
        created_at TEXT NOT NULL,
        CHECK((status='computed' AND grades_json IS NOT NULL AND evidence_json IS NOT NULL
               AND reason IS NULL) OR (status='failed' AND grades_json IS NULL
               AND evidence_json IS NULL AND reason IS NOT NULL AND length(trim(reason))>0))
    ) WITHOUT ROWID""")
    conn.execute(f"""CREATE INDEX IF NOT EXISTS gt_ai_lookup
                     ON gt_ai_attempts({','.join(_KEY)}, attempt)""")
    # REPLACE can silently delete a conflicting row with recursive_triggers off.
    match = ' AND '.join(f'{k}=NEW.{k}' for k in _KEY)
    for table, conflict in (
        ('gt_ai_versions', 'version=NEW.version'),
        ('gt_ai_attempts', f"attempt=NEW.attempt OR (status='computed' AND {match})"),
    ):
        for action in ('UPDATE', 'DELETE', 'INSERT'):
            guard = f'WHEN EXISTS(SELECT 1 FROM {table} WHERE {conflict})' if action == 'INSERT' else ''
            conn.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_guard_{action}
                BEFORE {action} ON {table} {guard}
                BEGIN SELECT RAISE(ABORT,'immutable AI reference'); END""")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _now():
    return datetime.now(timezone.utc).isoformat()


def register_version(conn, version, *, model, prompt_version, prompt_sha, rules_sha):
    if not (all(map(_text, (version, model, prompt_version, prompt_sha, rules_sha)))
            and _SHA.fullmatch(prompt_sha) and _SHA.fullmatch(rules_sha)):
        raise ValueError('AI 版本配置不完整')
    conn.execute('INSERT INTO gt_ai_versions VALUES(?,?,?,?,?,?)',
                 (version, model, prompt_version, prompt_sha, rules_sha, _now()))


def _exists(conn, table):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def list_versions(conn):
    if not _exists(conn, 'gt_ai_versions'):
        return []
    fields = ('version', 'model', 'prompt_version', 'prompt_sha', 'rules_sha', 'created_at')
    rows = conn.execute(f"SELECT {','.join(fields)} FROM gt_ai_versions ORDER BY created_at DESC, version")
    return [dict(zip(fields, row)) for row in rows]


def _check_bars(ds):
    market = ds['market']
    if market not in ZONES or ds['timezone'] != ZONES[market]:
        raise ValueError('市场或时区无效')
    previous = ''
    for bar in ds['bars']:
        stamp = bar['time']
        if str(datetime.strptime(stamp, '%Y-%m-%d %H:%M:%S')) != stamp or stamp <= previous:
            raise ValueError('小时行情时间无效')
        previous = stamp
        values = [bar[k] for k in _FIELDS]
        if not all(type(v) in (float, int) and isfinite(v) for v in values):
            raise ValueError('OHLCV 必须为有限数值')
        op, high, low, close, volume = values
        if not (0 < low <= min(op, close) <= max(op, close) <= high and volume >= 0):
            raise ValueError('OHLCV 范围无效')


def _check_ends(ds):
    if ds.get('bar_time_convention') != 'exchange_local_bar_end':
        raise ValueError('缺少小时收线证明')
    market = ds['market']
    for bar in ds['bars']:
        stamp = datetime.fromisoformat(bar['time'])
        day = stamp.date().isoformat()
        cal = calendar(market, stamp.year)
        if not cal.is_session(day):
            raise ValueError('非交易日')
        close = cal.session_close(day).tz_convert(ZONES[market]).tz_localize(None)
        clock = stamp.strftime('%H:%M:%S')
        if market == 'cn':
            valid = clock in ('10:30:00', '11:30:00', '14:00:00', '15:00:00')
        else:
            valid = stamp == close or (stamp.minute == 30 and stamp.second == 0
                                       and 10 <= stamp.hour and stamp < close)
            if market == 'hk':
                valid = ((valid and clock != '12:30:00') or clock in (
                    '12:00:00', '14:00:00', '15:00:00'))
        # Frozen HK feeds can include the closing auction in the last hourly bucket.
        if market == 'hk' and stamp == close + timedelta(minutes=10):
            continue
        if not valid or stamp > close:
            raise ValueError('非小时收线')


def _snapshot(conn, stock_id, holdout):
    if not _text(stock_id) or not isinstance(holdout, list) or not holdout:
        raise ValueError('缺少样本或留出清单')
    excluded = set()
    for item in holdout:
        if not _text(item['id']) or not _SHA.fullmatch(item['market_sha']) or item['id'] == stock_id:
            raise ValueError('留出样本或清单无效')
        excluded.add(item['market_sha'])
    row = conn.execute("""SELECT s.symbol,s.market,s.kline_end_time,
            CASE WHEN json_valid(s.score_card_json) THEN
                json_object('input_evidence', json_extract(s.score_card_json,'$.input_evidence'))
                WHEN s.score_card_json IS NOT NULL THEN 'invalid' END
        FROM stocks s JOIN stock_tags st ON st.stock_id=s.id JOIN tags t ON t.id=st.tag_id
        WHERE s.id=? AND s.is_gt_sample=1 GROUP BY s.id
        HAVING max(t.name='训练集') AND NOT max(t.name IN ('验证集','测试集'))""",
                       (stock_id,)).fetchone()
    if not row:
        raise ValueError('仅限库内训练 GT')
    symbol, market, cutoff, raw = row
    stock = dict(symbol=symbol, market=market, kline_end_time=cutoff,
                 score_card_json=raw)
    source = original_evidence(stock)
    hashes = {source.get('sha256')}
    if (source.get('dataset') or {}).get('period') != '1h' and _exists(conn, 'gt_analysis_inputs'):
        prepared = conn.execute("""SELECT evidence_json FROM gt_analysis_inputs
            WHERE stock_id=? AND cutoff=? AND original_sha256 IS ?""",
                                (stock_id, cutoff, source.get('sha256'))).fetchone()
        if prepared:
            source = json.loads(prepared[0])
            hashes.add(source['sha256'])
    _check_bars(source['dataset'])
    frame, _ = validate_frozen_frame(stock, source)
    source = legacy_us_closed_prefix(verified_cn_bar_ends(source), frame)
    ds = source['dataset']
    if not ds.get('cutoff') or ds['cutoff'] != ds['bars'][-1]['time']:
        raise ValueError('冻结行情截止时间与末根不一致')
    _check_ends(ds)
    hashes.update((source['sha256'], market_digest(ds)))
    hashes.add((source.get('historical_source') or {}).get('original_frozen_sha256'))
    if hashes & excluded:
        raise ValueError('命中留出行情')
    return source


def blind_packet(conn, stock_id, entry, *, holdout):
    """Only this return value may cross the model boundary."""
    try:
        source = _snapshot(conn, stock_id, holdout)
        n = entry['bar_number']
        if type(n) is not int or entry_context(source, dict(
                bar=n-1, direction=entry['direction'], entry_sha=entry['entry_sha'])) != entry:
            raise ValueError('入口不一致')
        if any(entry['entry_sha'] == item['market_sha'] for item in holdout):
            raise ValueError('入口前缀命中留出行情')
        ds = source['dataset']
        return dict(market=ds['market'], period='1h', timezone=ds['timezone'],
                    direction=entry['direction'],
                    bars=[{k: b[k] for k in ('time', *_FIELDS)} for b in ds['bars'][:n]])
    except (AttributeError, KeyError, TypeError, OverflowError, IndexError) as exc:
        raise ValueError('冻结输入或入口不完整') from exc


def validate_result(grades, evidence, n):
    if not isinstance(grades, dict) or grades.keys() != set(DIMS):
        raise ValueError('需要六维评级')
    if grades['dl'] not in ('S', 'C', '证据不足'):
        raise ValueError('DL 仅允许 S、C 或证据不足')
    if grades['dl'] == 'C':
        if any(grades[k] != '不适用' for k in ('sf', 'ty', 'dn')):
            raise ValueError('DL=C 时 SF、TY、DN 均须不适用')
        pair = grades['pt'], grades['lk']
        if pair != ('不适用', '不适用') and not all(g in ('S', 'A', 'B', 'C', '证据不足') for g in pair):
            raise ValueError('DL=C 时 PT、LK 须同时有观测或同时不适用')
    for dim, grade in grades.items():
        allowed = ('1st', '2nd', '3rd') if dim == 'sf' else ('S', 'A', 'B', 'C')
        if grade not in (*allowed, '不适用', '未形成', '证据不足'):
            raise ValueError('无效评级')
    if not isinstance(evidence, dict) or evidence.keys() != {'bar_numbers', 'reason'}:
        raise ValueError('需要证据 K 号及说明')
    bars = evidence['bar_numbers']
    if not (_text(evidence['reason']) and isinstance(bars, list) and bars
            and all(type(k) is int and 1 <= k <= n for k in bars)):
        raise ValueError('证据缺失或超出入口')


def record_attempt(conn, stock_id, version, entry, *, holdout, grades=None, evidence=None, reason=None):
    """Recheck under the caller's transaction. Leave commit/rollback to the caller."""
    if not conn.in_transaction:
        conn.execute('BEGIN IMMEDIATE')
    if not _text(version) or not conn.execute(
            'SELECT 1 FROM gt_ai_versions WHERE version=?', (version,)).fetchone():
        raise ValueError('未注册版本')
    blind_packet(conn, stock_id, entry, holdout=holdout)
    if reason is None:
        validate_result(grades, evidence, entry['bar_number'])
        result = ('computed', json.dumps(grades), json.dumps(evidence), None)
    elif _text(reason) and grades is None and evidence is None:
        result = ('failed', None, None, reason)
    else:
        raise ValueError('失败仅记录非空原因')
    conn.execute("""INSERT INTO gt_ai_attempts
        SELECT coalesce(max(attempt),0)+1,?,?,?,?,?,?,?,?,?,?,?,? FROM gt_ai_attempts""",
                 (version, stock_id, *(entry[k] for k in _ENTRY), *result, _now()))


def read_reference(conn, stock_id, version, entry, *, holdout):
    """B: exact current entry, including all retries. Never falls back to labels."""
    if not _text(version):
        raise ValueError('必须指定版本')
    result = dict(source='ai', version=version, stock_id=stock_id, status='missing_evidence', attempts=[])
    try:
        blind_packet(conn, stock_id, entry, holdout=holdout)
    except ValueError:
        return result
    result.update(entry=dict(entry), status='not_computed')
    if not _exists(conn, 'gt_ai_versions'):
        return result
    config = conn.execute("""SELECT model,prompt_version,prompt_sha,rules_sha,created_at
        FROM gt_ai_versions WHERE version=?""", (version,)).fetchone()
    if not config:
        return result
    result['config'] = dict(zip(('model','prompt_version','prompt_sha','rules_sha','created_at'), config))
    rows = conn.execute(f"""SELECT attempt,status,grades_json,evidence_json,reason,created_at
        FROM gt_ai_attempts WHERE {_WHERE} ORDER BY attempt""",
                        (version, stock_id, *(entry[k] for k in _ENTRY)))
    for attempt, status, grades, evidence, reason, created in rows:
        item = dict(attempt=attempt, status=status, created_at=created, reason=reason)
        if status == 'computed':
            try:
                grades, evidence = json.loads(grades), json.loads(evidence)
                validate_result(grades, evidence, entry['bar_number'])
                item.update(grades=grades, evidence=evidence)
                if '证据不足' in grades.values():
                    item['status'] = 'missing_evidence'
            except (ValueError, TypeError):
                item['status'] = 'missing_evidence'
                if isinstance(grades, dict) and grades.get('dl') in ('A', 'B'):
                    item.update(grades=grades, evidence=evidence,
                                reason=f"DL 原等级 {grades['dl']} 非法，该评级不可用")
        result['attempts'].append(item)
        result.update(item)
    return result


def read_legacy(conn, stock_id):
    columns = [f'{dim}_{field}' for dim in DIMS for field in ('grade', 'note')]
    columns.extend(('verdict', 'reason', 'created_at', 'updated_at'))
    row = conn.execute(f"SELECT {','.join(columns)} FROM labels WHERE stock_id=?", (stock_id,)).fetchone()
    return dict(source='legacy', version=None, model=None, prompt_version=None, prompt_sha=None,
                rules_sha=None, entry=None, labels=dict(zip(columns, row)) if row else None)
