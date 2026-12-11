"""Shared display-name metadata. Historical GT inputs never use network IO here."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from web.database import get_db


def meaningful_name(name, symbol):
    name = str(name or '').strip()
    return bool(name and len(name) <= 200 and name.casefold() != symbol.casefold()
                and name not in ('名称待补充', '未知', '暂无')
                and not re.search(r'[<>\x00-\x1f]', name))


def cached_name(conn, symbol, market):
    """Read only: safe inside an offline GT import transaction."""
    rows = conn.execute('''SELECT s.symbol_name, o.value AS override FROM stocks s
        LEFT JOIN settings o ON o.key='instrument_name_override:' || s.id
        WHERE s.symbol=? AND s.market=? ORDER BY s.updated_at DESC,s.created_at DESC,s.id''',
        (symbol, market)).fetchall()
    for row in rows:
        if meaningful_name(row['override'], symbol):
            return row['override'].strip(), '本地自定义名称'
    cache = conn.execute('SELECT value FROM settings WHERE key=?',
                         ('instrument_name_cache:'+market+':'+symbol,)).fetchone()
    candidates = []
    if cache:
        try:
            item = json.loads(cache['value'])
            if isinstance(item, dict) and meaningful_name(item.get('name'), symbol):
                candidates.append((item['name'].strip(), '本地名称缓存 / '+str(item.get('source') or '')))
        except (ValueError, TypeError):
            pass
    candidates.extend((row['symbol_name'].strip(), '已有品种资料') for row in rows if meaningful_name(row['symbol_name'], symbol))
    # Prefer an available Chinese name, without inventing a translation.
    candidates.sort(key=lambda item: not bool(re.search(r'[\u4e00-\u9fff]', item[0])))
    return candidates[0] if candidates else ('', '')


def resolve_name(symbol, market):
    with get_db() as conn:
        name, source = cached_name(conn, symbol, market)
    if name:
        return name, source
    from web.services.instrument_lookup import query_name
    name, source = query_name(symbol, market)
    if not meaningful_name(name, symbol):
        return '', '未查到名称，请核对代码或稍后重试'
    name = name.strip()
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        conn.execute('INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES (?,?,?)',
                     ('instrument_name_cache:'+market+':'+symbol,
                      json.dumps({'name': name, 'source': source, 'queried_at': now}, ensure_ascii=False), now))
    return name, source


def refresh_missing_names(stock_ids):
    """Explicit bounded maintenance; update display names only, never analyses."""
    stock_ids = list(dict.fromkeys(stock_ids))
    if not stock_ids or len(stock_ids) > 100:
        raise ValueError('每次请指定1至100条记录')
    placeholders = ','.join('?' for _ in stock_ids)
    with get_db() as conn:
        rows = [dict(row) for row in conn.execute(
            f'SELECT id,symbol,market,symbol_name FROM stocks WHERE id IN ({placeholders}) ORDER BY id', stock_ids)]
    if len(rows) != len(stock_ids):
        raise ValueError('指定记录不存在')
    pending = [r for r in rows if not meaningful_name(r['symbol_name'], r['symbol'])]
    keys = list(dict.fromkeys((r['symbol'], r['market']) for r in pending))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(keys, pool.map(lambda key: resolve_name(*key), keys)))
    report = []
    with get_db() as conn:
        for row in pending:
            name, source = results[(row['symbol'], row['market'])]
            current = conn.execute('SELECT symbol_name FROM stocks WHERE id=?', (row['id'],)).fetchone()
            override = conn.execute('SELECT 1 FROM settings WHERE key=?',
                                    ('instrument_name_override:'+row['id'],)).fetchone()
            status = 'unresolved'
            if not current or override or meaningful_name(current['symbol_name'], row['symbol']):
                status = 'skipped'
            elif name:
                conn.execute('UPDATE stocks SET symbol_name=? WHERE id=?', (name, row['id']))
                status = 'updated'
            report.append({**row, 'name': name, 'source': source, 'status': status})
    return {'requested': len(rows), 'already_named': len(rows)-len(pending),
            'updated': sum(r['status']=='updated' for r in report), 'items': report}
