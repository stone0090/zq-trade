"""Validated database settings, read on each operation without a process cache."""
from datetime import datetime, timedelta

INTEGER_SETTINGS = {
    'scan_interval_minutes': (60, 5, 1440),
    'focus_scan_interval_minutes': (10, 5, 1440),
    'daily_scan_hour': (23, 0, 23),
    'daily_scan_minute': (0, 0, 59),
    'scan_daily_max_attempts': (4, 1, 20),
    'notify_cooldown_minutes': (60, 0, 1440),
    'notify_max_attempts': (5, 1, 20),
    'notify_retry_base_seconds': (30, 5, 600),
    'notify_batch_size': (10, 1, 100),
    'scan_model_max_tokens': (8192, 256, 32768),
    'scan_model_read_timeout_seconds': (1200, 60, 3600),
    'scan_model_request_deadline_seconds': (1800, 60, 7200),
    'visual_live_source_ttl_seconds': (1800, 60, 7200),
    'visual_closed_source_ttl_seconds': (259200, 60, 604800),
}

def integer(conn, key):
    default, minimum, maximum = INTEGER_SETTINGS[key]
    row = conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
    try:
        value = int(row[0]) if row else default
        return value if minimum <= value <= maximum else default
    except (TypeError, ValueError):
        return default

def validate(key, value):
    if key in INTEGER_SETTINGS:
        _, minimum, maximum = INTEGER_SETTINGS[key]
        try:
            number = int(value)
            if not minimum <= number <= maximum:
                raise ValueError()
        except (TypeError, ValueError):
            name={'scan_daily_max_attempts':'每日每品种自动失败尝试上限','visual_live_source_ttl_seconds':'开市视觉输入有效期（秒）','visual_closed_source_ttl_seconds':'闭市视觉输入有效期（秒）','scan_interval_minutes':'品种扫描间隔（分钟）','focus_scan_interval_minutes':'重点关注复查间隔','daily_scan_hour':'每日筛选小时','daily_scan_minute':'每日筛选分钟','notify_cooldown_minutes':'同品种同方向提醒冷却分钟','notify_max_attempts':'每轮最多发送次数','notify_retry_base_seconds':'重试基准间隔（秒）','notify_batch_size':'每轮最多处理提醒数','scan_model_max_tokens':'模型输出token上限','scan_model_read_timeout_seconds':'模型读取超时（秒）','scan_model_request_deadline_seconds':'模型总期限（秒）'}[key]
            raise ValueError(f'{name}必须为 {minimum} 至 {maximum} 的整数')
    if key=='scan_strategy_profile':
        from web.services.scan_context import PROFILE
        if value!=PROFILE:raise ValueError('当前仅支持明确标准做多 ordinary 扫描；其他策略待实施')
    if key=='scan_model_enabled' and value not in ('0','1'):raise ValueError('模型开关必须为0或1')
    if key=='scan_model_transport_protocol' and value not in ('json_v1','sse_v1'):raise ValueError('模型传输协议无效')
    if key=='scan_model_base_url' and value:
        from web.services.vision_backend import validate_local_url
        validate_local_url(value)
    if key == 'scan_paused' and value not in ('0', '1'):
        raise ValueError('扫描暂停值无效')

def save(conn, items):
    """Commit settings and changed due dates together. Failed scans keep their retry schedule."""
    for key, value in items:
        validate(key, value)
    old_interval = integer(conn, 'scan_interval_minutes')
    old_focus_interval = integer(conn, 'focus_scan_interval_minutes')
    now = datetime.now().isoformat()
    for key, value in items:
        conn.execute('INSERT INTO settings(key,value,updated_at) VALUES (?,?,?) '
            'ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at',
            (key, value, now))
    new_interval = integer(conn, 'scan_interval_minutes')
    if new_interval != old_interval:
        rows = conn.execute("SELECT id,last_scan_success_at FROM stocks WHERE monitoring_state='enabled' "
            "AND end_date IS NULL AND horizon_version IS NULL AND scan_failures=0 AND last_scan_success_at IS NOT NULL").fetchall()
        for row in rows:
            due = (datetime.fromisoformat(row['last_scan_success_at']) + timedelta(minutes=new_interval)).isoformat()
            conn.execute('UPDATE stocks SET next_scan_at=? WHERE id=?', (due, row['id']))
    new_focus_interval = integer(conn, 'focus_scan_interval_minutes')
    if new_focus_interval != old_focus_interval:
        rows = conn.execute("SELECT f.stock_id,f.valid_from,f.next_check_at FROM scan_focus f JOIN stocks s ON s.id=f.stock_id WHERE s.scan_failures=0 AND f.valid_from<=? AND f.valid_until>?", (now, now)).fetchall()
        for row in rows:
            # Re-anchor successful active pools when settings change. Preserve
            # unopened pools and explicit failure retry schedules.
            from web.services.two_layer_scan import next_focus_tick
            due=next_focus_tick(row['valid_from'],now,new_focus_interval)
            end=conn.execute('SELECT valid_until FROM scan_focus WHERE stock_id=? AND valid_from=?',(row['stock_id'],row['valid_from'])).fetchone()[0]
            conn.execute('UPDATE scan_focus SET next_check_at=? WHERE stock_id=? AND valid_from=?',(min(due,end),row['stock_id'],row['valid_from']))
