"""模拟交易引擎"""
import uuid
import logging
import json
import math
from datetime import datetime
from typing import Optional

from web.database import get_db
from web.services.notifier import get_notifier
from web.services.state_machine import transition_stock

logger = logging.getLogger(__name__)


def _get_account(conn=None):
    if conn is None:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            return _get_account(conn)
    row = conn.execute("SELECT * FROM paper_account LIMIT 1").fetchone()
    if row:
        return dict(row)
    initial = _setting(conn, 'initial_capital', 100000, float)
    if not math.isfinite(initial) or initial <= 0:
        raise ValueError('初始资金必须为正数')
    aid, now = str(uuid.uuid4()), datetime.now().isoformat()
    conn.execute("INSERT INTO paper_account(id,initial_capital,current_capital,peak_equity,updated_at) VALUES (?,?,?,?,?)",
                 (aid, initial, initial, initial, now))
    return dict(conn.execute("SELECT * FROM paper_account WHERE id=?", (aid,)).fetchone())


def _setting(conn, key, default, cast=str):
    row = conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
    return cast(row['value']) if row and row['value'] else default


def _equity(conn, account):
    rows = conn.execute("SELECT po.*, s.last_price FROM paper_orders po JOIN stocks s ON s.id=po.stock_id WHERE po.status='open'").fetchall()
    unrealized = sum(((r['last_price'] or r['price']) - r['price']) * r['quantity'] * (1 if r['direction']=='long' else -1) for r in rows)
    return account['current_capital'] + unrealized


def _update_drawdown(conn, account):
    equity = _equity(conn, account)
    peak = max(account.get('peak_equity') or account['initial_capital'], equity)
    dd = max(account['max_drawdown'] or 0, (peak-equity)/peak*100 if peak>0 else 0)
    conn.execute('UPDATE paper_account SET peak_equity=?,max_drawdown=? WHERE id=?', (peak,round(dd,2),account['id']))
    return equity


def get_account_summary() -> dict:
    """获取账户概览"""
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        account = _get_account(conn)
        equity = _update_drawdown(conn, account)
        account = dict(conn.execute('SELECT * FROM paper_account WHERE id=?',(account['id'],)).fetchone())
        max_positions = _setting(conn, 'max_positions', 5, int)
        # 当前持仓
        open_orders = conn.execute(
            "SELECT * FROM paper_orders WHERE status='open' ORDER BY open_time DESC"
        ).fetchall()

        # 历史订单
        closed_orders = conn.execute(
            "SELECT * FROM paper_orders WHERE status='closed' ORDER BY close_time DESC LIMIT 50"
        ).fetchall()

    # 计算持仓浮动盈亏
    unrealized_pnl = 0.0
    positions = []
    for order in open_orders:
        o = dict(order)
        # 获取最新价
        with get_db() as conn:
            stock = conn.execute(
                "SELECT last_price,symbol_name,market FROM stocks WHERE id=?", (o['stock_id'],)
            ).fetchone()
        current_price = stock['last_price'] if stock and stock['last_price'] else o['price']
        if o['direction'] == 'long':
            pnl = (current_price - o['price']) * o['quantity']
            pnl_pct = (current_price - o['price']) / o['price'] * 100 if o['price'] else 0
        else:
            pnl = (o['price'] - current_price) * o['quantity']
            pnl_pct = (o['price'] - current_price) / o['price'] * 100 if o['price'] else 0
        o['symbol_name'] = stock['symbol_name'] if stock else ''
        o['market'] = stock['market'] if stock else ''
        o['current_price'] = current_price
        o['unrealized_pnl'] = round(pnl, 2)
        o['unrealized_pnl_pct'] = round(pnl_pct, 2)
        unrealized_pnl += pnl
        positions.append(o)

    win_rate = (account['win_trades'] / account['total_trades'] * 100
                if account['total_trades'] > 0 else 0)

    # 计算盈亏比
    with get_db() as conn:
        avg_win = conn.execute(
            "SELECT AVG(pnl) as avg FROM paper_orders WHERE status='closed' AND pnl > 0"
        ).fetchone()
        avg_loss = conn.execute(
            "SELECT AVG(ABS(pnl)) as avg FROM paper_orders WHERE status='closed' AND pnl < 0"
        ).fetchone()
    avg_w = avg_win['avg'] if avg_win and avg_win['avg'] else 0
    avg_l = avg_loss['avg'] if avg_loss and avg_loss['avg'] else 0
    profit_factor = round(avg_w / avg_l, 2) if avg_l > 0 else None

    return {
        "account": account,
        "positions": positions,
        "history": [dict(o) for o in closed_orders],
        "unrealized_pnl": round(unrealized_pnl, 2),
        "win_rate": round(win_rate, 1),
        "profit_factor": profit_factor,
        "open_count": len(positions),
        "max_positions": max_positions,
        "equity": round(equity, 2),
    }


def execute_paper_trade(stock: dict, direction='long', stop_loss=None, take_profit=None) -> Optional[dict]:
    """Create the order and holding state atomically; reject invalid or duplicate orders."""
    if direction != 'long':
        raise ValueError('当前策略仅支持做多')
    entry = stock.get('last_price')
    if entry is None or not math.isfinite(entry) or entry <= 0:
        raise ValueError('没有有效的开仓价格')
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        current = conn.execute('SELECT * FROM stocks WHERE id=?',(stock['id'],)).fetchone()
        if not current or current['end_date'] is not None or current['watch_status'] not in ('idle','watching','focused'):
            raise ValueError('只能对已入库且未持仓的品种开仓')
        if conn.execute("SELECT 1 FROM paper_orders WHERE stock_id=? AND status='open'",(stock['id'],)).fetchone():
            raise ValueError('该品种已有持仓，不能重复下单')
        account = _get_account(conn)
        count = conn.execute("SELECT COUNT(*) FROM paper_orders WHERE status='open'").fetchone()[0]
        maximum = _setting(conn,'max_positions',5,int)
        if count >= maximum:
            raise ValueError(f'已达最大持仓数{maximum}')
        risk = _setting(conn,'risk_pct',_setting(conn,'risk_per_trade',1.0,float),float)
        if not math.isfinite(risk) or not 0 < risk <= 100:
            raise ValueError('单笔风险必须在0到100%之间')
        if stop_loss is None:
            method = _setting(conn,'stop_loss_type','percent')
            card = json.loads(current['score_card_json'] or '{}')
            if method == 'percent':
                pct = _setting(conn,'stop_loss_pct',5.0,float)
                if not 0 < pct < 100:
                    raise ValueError('百分比止损必须在0到100%之间')
                stop_loss = entry * (1-pct/100)
            elif method == 'atr':
                atr = card.get('risk_metadata',{}).get('atr')
                if not atr or atr <= 0:
                    raise ValueError('缺少ATR数据，请先重新分析或提供止损价')
                multiple = _setting(conn,'atr_multiplier',2.0,float)
                if multiple <= 0:
                    raise ValueError('ATR倍数必须大于0')
                stop_loss = entry - atr*multiple
            elif method == 'structure':
                stop_loss = card.get('dl_result',{}).get('range_low')
                if not stop_loss:
                    raise ValueError('缺少结构止损数据，请先重新分析')
            else:
                raise ValueError('不支持的止损方式')
        stop_loss = round(stop_loss, 4)
        if not math.isfinite(stop_loss) or not 0 < stop_loss < entry:
            raise ValueError('做多止损价必须大于0且低于开仓价')
        per_share = entry-stop_loss
        take_profit = round(take_profit if take_profit is not None else entry+3*per_share,4)
        if not math.isfinite(take_profit) or take_profit <= entry:
            raise ValueError('做多止盈价必须高于开仓价')
        equity = _update_drawdown(conn,account)
        scale = 0.5 if (current['position_size'] or '').startswith('0.5R') else 1
        reserved = conn.execute("SELECT COALESCE(SUM(price*quantity),0) FROM paper_orders WHERE status='open'").fetchone()[0]
        available = max(0,account['current_capital']-reserved)
        quantity = min(int(equity*risk/100*scale/per_share), int(available/entry))
        if quantity < 1:
            raise ValueError('资金或风险预算不足以买入1股')
        oid, now = str(uuid.uuid4()), datetime.now().isoformat()
        conn.execute("""INSERT INTO paper_orders(id,stock_id,symbol,direction,order_type,price,quantity,
                    stop_loss,take_profit,status,open_time,created_at)
                    VALUES (?,?,?,'long','market',?,?,?,?,'open',?,?)""",
                     (oid,stock['id'],current['symbol'],entry,quantity,stop_loss,take_profit,now,now))
        conn.execute("UPDATE stocks SET watch_status='holding',updated_at=? WHERE id=?",(now,stock['id']))
    return dict(ok=True,order_id=oid,symbol=current['symbol'],direction='long',price=entry,
                quantity=quantity,stop_loss=stop_loss,take_profit=take_profit)


def check_stop_loss_take_profit(stock: dict) -> Optional[dict]:
    """检查持仓的止损止盈"""
    current_price = stock.get('last_price')
    if not current_price:
        return None

    with get_db() as conn:
        orders = conn.execute(
            "SELECT * FROM paper_orders WHERE stock_id=? AND status='open'",
            (stock['id'],)
        ).fetchall()

    for order in orders:
        o = dict(order)
        reason = None

        if o['direction'] == 'long':
            if o['stop_loss'] and current_price <= o['stop_loss']:
                reason = 'stop_loss'
            elif o['take_profit'] and current_price >= o['take_profit']:
                reason = 'take_profit'
        else:
            if o['stop_loss'] and current_price >= o['stop_loss']:
                reason = 'stop_loss'
            elif o['take_profit'] and current_price <= o['take_profit']:
                reason = 'take_profit'

        if reason:
            close_order(o['id'], current_price, reason)
            return {"closed": True, "reason": reason, "order_id": o['id']}

    return {"closed": False}


def close_order(order_id: str, close_price: float, reason: str = "manual") -> dict:
    """平仓"""
    if not math.isfinite(close_price) or close_price <= 0:
        return {'ok': False, 'message': '平仓价必须为正数'}
    now = datetime.now().isoformat()

    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        order = conn.execute(
            "SELECT * FROM paper_orders WHERE id=?", (order_id,)
        ).fetchone()
        if not order:
            return {"ok": False, "message": "订单不存在"}
        if order['status'] != 'open':
            return {"ok": False, "message": "订单已关闭"}

        o = dict(order)
        if o['direction'] == 'long':
            pnl = (close_price - o['price']) * o['quantity']
            pnl_pct = (close_price - o['price']) / o['price'] * 100
        else:
            pnl = (o['price'] - close_price) * o['quantity']
            pnl_pct = (o['price'] - close_price) / o['price'] * 100

        pnl = round(pnl, 2)
        pnl_pct = round(pnl_pct, 2)

        conn.execute(
            """UPDATE paper_orders
               SET status='closed', close_time=?, close_price=?,
                   close_reason=?, pnl=?, pnl_pct=?
               WHERE id=?""",
            (now, close_price, reason, pnl, pnl_pct, order_id)
        )

        # 更新账户
        account = conn.execute("SELECT * FROM paper_account LIMIT 1").fetchone()
        if account:
            new_capital = account['current_capital'] + pnl
            new_total = account['total_trades'] + 1
            new_wins = account['win_trades'] + (1 if pnl > 0 else 0)
            new_total_pnl = account['total_pnl'] + pnl
            peak = account['peak_equity'] or account['initial_capital']
            max_dd = account['max_drawdown']

            conn.execute(
                """UPDATE paper_account
                   SET current_capital=?, total_trades=?, win_trades=?,
                       total_pnl=?, max_drawdown=?, updated_at=?
                   WHERE id=?""",
                (new_capital, new_total, new_wins, new_total_pnl,
                 round(max_dd, 2), now, account['id'])
            )

        remaining = conn.execute("SELECT 1 FROM paper_orders WHERE stock_id=? AND status='open'",(o['stock_id'],)).fetchone()
        if not remaining:
            conn.execute("UPDATE stocks SET watch_status='idle',updated_at=? WHERE id=?",(now,o['stock_id']))
        if account:
            fresh = dict(conn.execute('SELECT * FROM paper_account WHERE id=?',(account['id'],)).fetchone())
            _update_drawdown(conn,fresh)

    # 发送通知
    notifier = get_notifier()
    if notifier:
        emoji = "+" if pnl > 0 else ""
        notifier.send_card(
            f"平仓通知: {o['symbol']}",
            {
                "品种": o['symbol'],
                "方向": o['direction'],
                "开仓价": str(o['price']),
                "平仓价": str(close_price),
                "盈亏": f"{emoji}{pnl} ({emoji}{pnl_pct}%)",
                "原因": reason,
            }
        )

    logger.info(f"[平仓] {o['symbol']}: {reason}, PnL={pnl} ({pnl_pct}%)")
    return {"ok": True, "pnl": pnl, "pnl_pct": pnl_pct, "reason": reason}


def get_open_positions() -> list:
    """获取当前持仓"""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT po.*, s.symbol_name, s.last_price, s.market
               FROM paper_orders po
               JOIN stocks s ON s.id = po.stock_id
               WHERE po.status = 'open'
               ORDER BY po.open_time DESC"""
        ).fetchall()
    return [dict(r) for r in rows]


def get_trade_history(limit: int = 50) -> list:
    """获取历史交易"""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT po.*, s.symbol_name, s.market
               FROM paper_orders po
               JOIN stocks s ON s.id = po.stock_id
               WHERE po.status = 'closed'
               ORDER BY po.close_time DESC
               LIMIT ?""",
            (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
