"""One coverage sweep feeds the existing bounded analysis worker."""
import logging
import threading
import uuid
from datetime import datetime, timezone
from web.database import get_db
from web.services.analysis_tasks import get_task_manager, TaskConflict, QueueFull
from web.services.market_clock import market_open

logger=logging.getLogger(__name__)
_sweep_lock=threading.Lock()

def interval_minutes(conn):
    from web.services.runtime_settings import integer
    return integer(conn, 'scan_interval_minutes')

def paused(conn):
    row=conn.execute("SELECT value FROM settings WHERE key='scan_paused'").fetchone()
    return bool(row and row[0]=='1')

def submit_scan(stock_ids=None, automatic=False, layer='legacy', day=None, source=None):
    if not _sweep_lock.acquire(blocking=False):
        raise TaskConflict('正在提交扫描，请稍后重试')
    try:
        now=datetime.now().isoformat()
        run_id=str(uuid.uuid4())
        with get_db() as conn:
            if automatic and paused(conn):
                return {'paused':True,'submitted':0,'skipped':0}
            args=[]
            where="monitoring_state='enabled' AND end_date IS NULL"
            if stock_ids is not None:
                if not stock_ids:raise ValueError('请至少选择一个品种')
                where+=' AND id IN ('+','.join('?' for _ in stock_ids)+')';args.extend(stock_ids)
            if layer=='focus':
                # Validity and due must match the same focus row. An expired
                # historical row must not make today's future slot executable.
                focus_where="valid_from<=? AND valid_until>?";args.extend([now,now])
                if automatic:focus_where+=" AND next_check_at<=?";args.append(now)
                where+=" AND id IN (SELECT stock_id FROM scan_focus WHERE "+focus_where+")"
            elif automatic:
                where+=' AND (next_scan_at IS NULL OR next_scan_at<=?)';args.append(now)
            if automatic and layer in ('daily','attention'):
                from web.services.runtime_settings import integer
                where+=" AND NOT EXISTS (SELECT 1 FROM scan_daily_targets d WHERE d.stock_id=stocks.id AND d.day=? AND d.failures>=?)"
                args.extend([day,integer(conn,'scan_daily_max_attempts')])
            rows=conn.execute('SELECT * FROM stocks WHERE '+where+' ORDER BY COALESCE(next_scan_at,\'\'),created_at,id',args).fetchall()
            if stock_ids is not None and len(rows)!=len(set(stock_ids)):
                raise ValueError('部分品种不存在或未启用')
            from web.services.security_status import blocked
            suspended=[r['id'] for r in rows if blocked(conn,r['id'])]
            if stock_ids is not None and suspended:raise ValueError('所选证券已证实停牌，无法实时扫描')
            rows=[r for r in rows if r['id'] not in suspended]
            total=len(rows)
            if layer=='attention':
                # Existing tasks must not consume a minute's
                # scarce dispatch slots ahead of actually eligible instruments.
                active={r[0] for r in conn.execute("SELECT stock_id FROM analysis_tasks WHERE state IN ('queued','running')")}
                rows=[r for r in rows if r['id'] not in active]
                if automatic:
                    rows=[r for r in rows if r['opportunity_horizon']=='soon' or not r['scan_deadline_at'] or (r['scan_window_start_at']<=now<r['scan_deadline_at'])]
                rows.sort(key=lambda r:(0 if r['opportunity_horizon']=='soon' else 1,r['scan_deadline_at'] or '9999',{'week':0,'fortnight':1,'other':2}.get(r['opportunity_horizon'],0),r['next_scan_at'] or '',r['created_at'],r['id']))
            if layer in ('daily','attention') and source!='research_manual':
                # Durable attempt budget bounds manual calls, minute sweeps and
                # restart retries together. Unsubmitted targets remain pending.
                conn.execute('BEGIN IMMEDIATE')
                minute=now[:16]
                conn.execute('INSERT OR IGNORE INTO scan_daily_dispatch_budget VALUES(?,0)',(minute,))
                used=conn.execute('SELECT reserved FROM scan_daily_dispatch_budget WHERE minute=?',(minute,)).fetchone()[0]
                rows=rows[:max(0,20-used)]
                conn.execute('UPDATE scan_daily_dispatch_budget SET reserved=reserved+? WHERE minute=?',(len(rows),minute))
                conn.execute('DELETE FROM scan_daily_dispatch_budget WHERE minute<?',(minute[:10],))
            conn.execute('INSERT INTO scan_runs(id,source,started_at,total) VALUES (?,?,?,?)',(run_id,source or ('scheduled' if automatic else 'manual'),now,total))
            if layer!='legacy':conn.execute('INSERT INTO scan_run_layers VALUES(?,?,?)',(run_id,layer,day))
        manager=get_task_manager();submitted=skipped=errors=0
        for stock in rows:
            if (automatic and layer!='attention') or layer=='focus':
                try:
                    if not market_open(stock['market'],datetime.now(timezone.utc)):
                        skipped+=1;continue
                except Exception as exc:
                    errors+=1
                    with get_db() as conn:
                        conn.execute('UPDATE stocks SET scan_error=? WHERE id=?',(f'交易日历不可用: {exc}'[:2000],stock['id']))
                    continue
            try:
                if layer in ('daily','attention'):
                    with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='queued' WHERE day=? AND stock_id=?",(day,stock['id']))
                manager.submit([stock['id']],purpose='scan',scan_run_id=run_id)
                submitted+=1
            except LookupError:
                errors+=1
            except (TaskConflict,QueueFull):
                if layer in ('daily','attention'):
                    with get_db() as c:c.execute("UPDATE scan_daily_targets SET state='pending' WHERE day=? AND stock_id=? AND state='queued'",(day,stock['id']))
                skipped+=1 # Due date is preserved; the next sweep can pick it up.
        with get_db() as conn:
            if automatic and submitted==0 and errors==0:
                conn.execute('DELETE FROM scan_runs WHERE id=?',(run_id,))
                if layer!='legacy':conn.execute('DELETE FROM scan_run_layers WHERE run_id=?',(run_id,))
            else:
                conn.execute('UPDATE scan_runs SET submitted=?,skipped=?,errors=? WHERE id=?',(submitted,skipped,errors,run_id))
        return {'run_id':run_id,'total':total,'submitted':submitted,'skipped':skipped,'errors':errors,'deferred':total-len(rows),'batch_limit':20 if layer in ('daily','attention') else None}
    finally:
        _sweep_lock.release()


def submit_research_parent(stock_id, evaluation_stage):
    """Explicit targeted research recheck using the real two-layer worker.

    Entry review is an explicit manual selection, not an automatic focus-pool
    sweep or a statement that the instrument already has entry qualification.
    """
    if evaluation_stage not in ('daily_pool', 'entry_review'):
        raise ValueError('研究父扫描必须明确选择 daily_pool 或 entry_review')
    layer = {'daily_pool': 'daily', 'entry_review': 'focus'}[evaluation_stage]
    run_id = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute('INSERT INTO scan_runs(id,source,started_at,total) VALUES(?,?,?,1)',
                     (run_id, 'research_manual', now))
        conn.execute('INSERT INTO scan_run_layers VALUES(?,?,?)', (run_id, layer, None))
    from web.services.analysis_tasks import get_task_manager as research_manager
    try:
        batch = research_manager().submit([stock_id], purpose='scan', scan_run_id=run_id)
    except Exception:
        with get_db() as conn:
            conn.execute('UPDATE scan_runs SET errors=1 WHERE id=?', (run_id,))
        raise
    with get_db() as conn:
        conn.execute('UPDATE scan_runs SET submitted=1 WHERE id=?', (run_id,))
    return {**batch, 'scan_run_id': run_id, 'evaluation_stage': evaluation_stage}
