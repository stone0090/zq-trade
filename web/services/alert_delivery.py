"""Durable notification outbox, bounded retries, stale-alert suppression."""
import json
import logging
import threading
from datetime import datetime,timedelta
from web.database import get_db
from web.services.notifier import get_notifier

logger=logging.getLogger(__name__)
_delivery_lock=threading.Lock()
from web.services.runtime_settings import integer

def alert_fields(row,result,base):
    """Same readable content for delivery and the explicit formatting test."""
    grades=result.get('grades') or {}
    def readable_time(value):
        try:return datetime.fromisoformat(value).strftime('%Y-%m-%d %H:%M:%S')
        except (ValueError,TypeError):return value or '待核'
    price=float(result['last_price'])
    price_text=(format(price,'.4f') if price>=1 else format(price,'.8f')).rstrip('0').rstrip('.')
    return {'股票':row['symbol'],'方向':{'long':'做多','short':'做空'}.get(row['direction'],'待形成'),
            '行情时间':readable_time(row['data_time']),'分析时间':readable_time(row.get('result_created_at') or row.get('last_seen_at') or row.get('created_at','')),
            '六维评级':' / '.join(k.upper()+': '+str(grades.get(k+'_grade') or '待定') for k in ('dl','pt','lk','sf','ty','dn')),
            '参考价格':price_text,
            '机会编号':row['id'],'详情链接':base+'/opportunities/'+row['id'],
            '资格':'形态机会提醒，不代表基本面、成本或仓位已核验',
            '操作':'请自行查看图表并完成交易计划后决定是否下单'}

def recover_delivery():
    with get_db() as conn:
        conn.execute("UPDATE notification_outbox SET state='failed',last_error='发送中服务重启，将重试' WHERE state='sending'")

def deliver_due(limit=None):
    if not _delivery_lock.acquire(blocking=False):return 0
    sent=0
    try:
        from web.services.opportunities import mark_stale_opportunities
        mark_stale_opportunities()
        with get_db() as conn:
            batch_size=integer(conn,'notify_batch_size') if limit is None else limit
        for _ in range(batch_size):
            now=datetime.now().isoformat()
            with get_db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                row=conn.execute("""SELECT o.*, q.id AS delivery_id,q.attempts,r.result_json,r.data_time,r.created_at AS result_created_at
                    FROM notification_outbox q JOIN opportunities o ON o.id=q.opportunity_id
                    JOIN scan_results r ON r.id=o.latest_result_id
                    WHERE q.state IN ('pending','failed') AND q.next_attempt_at<=? AND q.attempts<?
                    ORDER BY q.created_at LIMIT 1""",(now,integer(conn,'notify_max_attempts'))).fetchone()
                if not row:break
                row=dict(row)
                stock=conn.execute('SELECT monitoring_state,market FROM stocks WHERE id=?',(row['stock_id'],)).fetchone()
                from web.services.security_status import blocked
                if blocked(conn,row['stock_id']) or not row['active'] or row['validity'] != 'active' or not stock or stock['monitoring_state']!='enabled':
                    state='blocked' if row['active'] and row['validity']=='unknown' else 'cancelled'
                    conn.execute('UPDATE notification_outbox SET state=?,last_error=? WHERE id=?',(state,'机会已失效或品种未启用',row['delivery_id']))
                    continue
                # Requalify queued evidence with current policy, including pre-upgrade outboxes.
                from core.decision import decision_for_result
                result = json.loads(row['result_json'])
                if result.get('engine') == 'vision-rules-v1' and result.get('score_card', {}).get('model_judgement_verified') is not True:
                    conn.execute("UPDATE notification_outbox SET state='blocked',last_error='本地模型尚未通过质量验收' WHERE id=?", (row['delivery_id'],))
                    continue
                current_decision = decision_for_result(result)
                if not current_decision['alert']['eligible']:
                    conn.execute("UPDATE notification_outbox SET state='blocked',last_error=? WHERE id=?",
                                 (current_decision['alert']['reason'], row['delivery_id']))
                    continue
                try:
                    from web.services.market_clock import validate_data_time,market_open
                    if not market_open(stock['market']):raise ValueError('市场未开市')
                    validate_data_time(stock['market'],row['data_time'])
                except ValueError:
                    conn.execute("UPDATE opportunities SET validity='unknown' WHERE id=?",(row['id'],))
                    conn.execute("UPDATE notification_outbox SET state='blocked',last_error='行情已过期，等待重新扫描' WHERE id=?",(row['delivery_id'],))
                    continue
                previous=conn.execute("SELECT MAX(q.sent_at) FROM notification_outbox q JOIN opportunities o ON o.id=q.opportunity_id WHERE q.state='sent' AND o.symbol=? AND o.direction=? AND o.strategy_mode=? AND q.id!=?",(row['symbol'],row['direction'],row['strategy_mode'],row['delivery_id'])).fetchone()[0]
                if previous:
                    release=datetime.fromisoformat(previous)+timedelta(minutes=integer(conn,'notify_cooldown_minutes'))
                    if release>datetime.now():
                        conn.execute("UPDATE notification_outbox SET state='pending',next_attempt_at=?,last_error='同品种同方向提醒冷却中' WHERE id=?",(release.isoformat(),row['delivery_id']))
                        continue
                notifier=get_notifier()
                if not notifier:
                    conn.execute("UPDATE notification_outbox SET state='failed',last_error='未配置通知渠道',next_attempt_at=? WHERE id=?",((datetime.now()+timedelta(minutes=1)).isoformat(),row['delivery_id']))
                    continue
                conn.execute("UPDATE notification_outbox SET state='sending',attempts=attempts+1,claimed_at=? WHERE id=?",(now,row['delivery_id']))
            # The HTTP request is outside the write transaction. Delivery can be at least once on crash.
            result=json.loads(row['result_json'])
            from web import config
            with get_db() as conn:
                configured=conn.execute("SELECT value FROM settings WHERE key='opportunities_base_url'").fetchone()
            base=(configured[0].strip().rstrip('/') if configured and configured[0].strip() else config.PUBLIC_URL)
            try:
                ok=notifier.send_card(f"交易机会待复核: {row['symbol']}",alert_fields(row,result,base))
                error='' if ok else '通知渠道返回发送失败'
                if not ok:
                    with get_db() as conn:
                        last=conn.execute("SELECT error_message FROM notifications WHERE status='failed' AND content LIKE ? ORDER BY created_at DESC LIMIT 1",('%'+row['id']+'%',)).fetchone()
                    if last and last[0]:error=last[0]
            except Exception as exc:
                ok=False;error=str(exc)[:1000]
            with get_db() as conn:
                attempt=row['attempts']+1
                due=(datetime.now()+timedelta(seconds=min(3600,integer(conn,'notify_retry_base_seconds')*2**attempt))).isoformat()
                conn.execute("""UPDATE notification_outbox SET state=?,last_error=?,sent_at=?,next_attempt_at=? WHERE id=?""",
                    ('sent' if ok else 'failed',error,datetime.now().isoformat() if ok else None,due,row['delivery_id']))
            sent+=int(ok)
        return sent
    finally:
        _delivery_lock.release()
