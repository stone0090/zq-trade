"""Case context is independent of a weekly date and of a price trend.

Reviews supplement immutable teaching packages on the same GT identity. They
never alter a manual label or use an algorithm result as teacher evidence.
"""
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from web.database import get_connection
from web import config


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


def load_quality_scope(stock_id, label, context, score_card):
    """Show the review only while the case, original input and label still match."""
    try:
        records = json.loads((config.DATA_DIR / 'gt-quality-review.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(records, dict) or not label or not context:
        return None
    record = records.get(stock_id)
    if not isinstance(record, dict):
        return None
    original_input = (score_card or {}).get('input_evidence') or {}
    if (record.get('label_sha256') != digest(dict(label))
            or record.get('review_sha256') != digest(context)
            or record.get('original_input_sha256') != original_input.get('sha256')):
        return None
    return record.get('dimensions')


def migrate(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_context_reviews (
        stock_id TEXT PRIMARY KEY REFERENCES stocks(id) ON DELETE CASCADE,
        review_json TEXT NOT NULL, review_sha256 TEXT NOT NULL,
        updated_at TEXT NOT NULL)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_context_review_history (
        stock_id TEXT NOT NULL, review_sha256 TEXT NOT NULL,
        review_json TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(stock_id, review_sha256))''')


def load(stock_id, db_path=None):
    conn = get_connection(db_path)
    try:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='gt_context_reviews'").fetchone()
        row = conn.execute('SELECT * FROM gt_context_reviews WHERE stock_id=?', (stock_id,)).fetchone() if exists else None
        if not row:
            return None
        review = json.loads(row['review_json'])
        if digest(review) != row['review_sha256']:
            raise ValueError('GT时点方向复核记录指纹不符')
        return review
    finally:
        conn.close()


def save_review(conn, review):
    """Append a review revision without replacing the GT or its labels."""
    stock = conn.execute('SELECT * FROM stocks WHERE id=? AND is_gt_sample=1', (review['stock_id'],)).fetchone()
    if not stock or (stock['symbol'], stock['market']) != (review['symbol'], review['market']):
        raise ValueError('GT复核身份不符')
    if review.get('schema') != 'gt-context-review-v1':
        raise ValueError('GT复核格式不符')
    raw = json.dumps(review, ensure_ascii=False, sort_keys=True)
    sha = digest(review)
    previous = conn.execute('SELECT review_sha256,review_json FROM gt_context_reviews WHERE stock_id=?',
                            (stock['id'],)).fetchone()
    if previous and digest(json.loads(previous['review_json'])) != previous['review_sha256']:
        raise ValueError('已有GT复核记录指纹不符；拒绝覆盖或跳过损坏记录')
    if previous and previous['review_sha256'] == sha:
        return False
    now = datetime.now().astimezone().isoformat()
    conn.execute('INSERT OR IGNORE INTO gt_context_review_history VALUES(?,?,?,?)',
                 (stock['id'], sha, raw, now))
    conn.execute('''INSERT INTO gt_context_reviews VALUES(?,?,?,?)
        ON CONFLICT(stock_id) DO UPDATE SET review_json=excluded.review_json,
        review_sha256=excluded.review_sha256,updated_at=excluded.updated_at''',
                 (stock['id'], raw, sha, now))
    return True


def _checked_file(ref):
    path = Path(ref['path'])
    if not path.is_absolute() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != ref['sha256']:
        raise ValueError('决策时点证据文件指纹不符')
    return path


def checked_context(stock, db_path=None):
    """Require a source-bound *decision* candle, not an arbitrary crosshair.

    A short case is identified but blocked until the complete six-dimensional
    engine supports short. It must never silently fall back to long.
    """
    review = load(stock['id'], db_path)
    if review and review.get('origin') == 'user_reference':
        raise ValueError('用户主动标注基准暂按正确保留；老师案例复核和程序优化后再回看')
    if review and review.get('review_status') == 'source_identity_misattribution':
        raise ValueError('原老师材料对应另一品种，已撤回本例来源支持；保留原GT及标注待修订')
    if review and review.get('review_status') == 'future_plan_no_actual_entry':
        raise ValueError('本例是未来观察计划，尚无实际开仓入口，不能按已触发做多案例重放')
    if review and review.get('period') not in (None, '1h'):
        raise ValueError('老师原案例周期不是一小时，禁止套用当前小时行情重放')
    if review and review.get('direction_status') == 'confirmed' and review.get('direction') == 'short':
        raise ValueError('本例为做空；当前完整六维引擎尚不支持空头重放，禁止套用做多分析')
    if review and review.get('teacher_entry_mode') == 'experience':
        raise ValueError('老师按经验型入口许可；当前标准模式不能替代经验型分析，禁止据此计算老师一致率')
    if not review or review.get('time_status') != 'confirmed':
        raise ValueError('老师决策K线截止尚未确认；周会日期、收盘快照和光标日期不能代替')
    if review.get('direction_status') != 'confirmed' or review.get('direction') not in ('long', 'short'):
        raise ValueError('老师所评方向尚未确认，不能默认做多')
    if review.get('source_price_basis_status') == 'mismatch':
        raise ValueError('老师所评K线时点已定位，但原帧四价与冻结行情不一致；先核对行情口径，禁止据此重放或计算老师一致率')
    if review.get('case_scope') != 'entry' or review.get('entry_state') != 'closed_bar':
        raise ValueError('持仓、假设或盘中案例尚未绑定到可重放的开仓收线状态')
    mode = review.get('teacher_entry_mode')
    if mode != 'standard':
        name = {'aggressive': '激进入口', 'risk_reduced': '减风险入口',
                'recovery': '恢复入口', 'pullback_prerequisite': '回踩前提'}.get(mode)
        if name:
            raise ValueError(f'本例是{name}；对应分支尚未实现，禁止套用标准模式重放')
        raise ValueError('老师所评入口模式尚未确认，禁止默认套用标准模式重放')
    if stock['market'] not in ('cn', 'us'):
        raise ValueError('当前老师案例重放仅支持已核定的A股和美股交易所时间')
    cutoff = datetime.fromisoformat(review['teacher_decision_time'])
    if cutoff.tzinfo is None:
        raise ValueError('老师决策截止须包含交易所时区')
    zone = ZoneInfo('Asia/Shanghai' if stock['market'] == 'cn' else 'America/New_York')
    local = cutoff.astimezone(zone).replace(tzinfo=None).isoformat(sep=' ', timespec='seconds')
    if local != stock.get('kline_end_time') or review.get('period') != '1h':
        raise ValueError('当前冻结输入未对齐老师决策截止和一小时周期')
    evidence = (json.loads(stock.get('score_card_json') or '{}').get('input_evidence') or {})
    if review.get('input_sha256') != evidence.get('sha256'):
        raise ValueError('时点方向复核与当前冻结行情指纹不符')
    dataset = evidence.get('dataset') or {}
    if (digest(dataset) != evidence.get('sha256') or dataset.get('period') != '1h'
            or dataset.get('timezone') != zone.key
            or dataset.get('bar_time_convention') != 'exchange_local_bar_end'
            or review.get('bar_time_convention') != 'exchange_local_bar_end'):
        raise ValueError('冻结行情缺少一致的交易所时区、收线标签或有效指纹')
    conn = get_connection(db_path)
    try:
        materials = [dict(r) for r in conn.execute('''SELECT package_id,case_id,source_package_sha256,source_root
                  FROM gt_teacher_materials WHERE stock_id=? ORDER BY package_id,case_id''', (stock['id'],))]
        links = [{k: r[k] for k in ('package_id', 'case_id', 'source_package_sha256')} for r in materials]
        if not links or review.get('source_bindings') != links:
            raise ValueError('时点方向复核与老师来源绑定不符')
        for material in materials:
            package = Path(material['source_root']) / material['package_id'] / 'package.json'
            _checked_file({'path': str(package), 'sha256': material['source_package_sha256']})
    finally:
        conn.close()
    refs = review.get('decision_evidence') or []
    roles = {ref.get('role') for ref in refs}
    if not {'decision_frame', 'teacher_context'} <= roles:
        raise ValueError('缺老师所指K线原帧或对应点评上下文证据')
    for ref in refs:
        _checked_file(ref)
    return review


def availability(stock, db_path=None):
    if not stock.get('is_gt_sample'):
        return True, None
    try:
        checked_context(stock, db_path)
        return True, None
    except (ValueError, KeyError, TypeError, OSError) as error:
        return False, str(error)
