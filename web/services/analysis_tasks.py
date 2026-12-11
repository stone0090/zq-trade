"""One bounded worker, durable task states, and conditional result publication."""
import json
import logging
import queue
import threading
import uuid
from datetime import datetime
from pathlib import Path

from web import config
from web.database import get_connection
from web.services.analysis_contract import AnalysisResult, DIMENSIONS

logger = logging.getLogger(__name__)
ACTIVE = ('queued', 'running')

class TaskConflict(ValueError):
    pass

class QueueFull(ValueError):
    pass

class AnalysisTaskManager:
    def __init__(self, db_path, chart_dir, csv_path, limit=32, analyze=None, fundamentals=None):
        self.db_path = Path(db_path)
        self.chart_dir = str(chart_dir)
        self.csv_path = Path(csv_path)
        self.limit = limit
        self.analyze = analyze
        self.fundamentals = fundamentals
        self._queue = queue.Queue(maxsize=limit)
        self._lock = threading.RLock()
        self._stopping = threading.Event()
        self._thread = None

    def connection(self):
        return get_connection(self.db_path)

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stopping.clear()
            self._thread = threading.Thread(target=self._worker, name='zq-analysis', daemon=True)
            self._thread.start()

    def submit(self, stock_ids, with_fundamentals=False, start_worker=True, purpose="analysis", scan_run_id=None):
        stock_ids = list(dict.fromkeys(stock_ids))
        if not stock_ids:
            raise ValueError('没有待分析的股票')
        if len(stock_ids) > self.limit:
            raise QueueFull(f'单次最多提交 {self.limit} 个分析任务')
        if self.analyze is None:
            from web.services.gt_inputs import prepare
            conn = self.connection()
            try:
                rows = conn.execute('SELECT * FROM stocks WHERE id IN (' + ','.join('?' for _ in stock_ids) + ')', stock_ids).fetchall()
            finally:
                conn.close()
            for row in rows:
                try:
                    prepare(dict(row), db_path=self.db_path)
                except (ValueError, OSError) as error:
                    raise TaskConflict(str(error)) from error
        with self._lock:
            if self._stopping.is_set():
                raise TaskConflict('服务正在停止，请稍后重试')
            conn = self.connection()
            try:
                conn.execute('BEGIN IMMEDIATE')
                active = conn.execute("SELECT COUNT(*) FROM analysis_tasks WHERE state IN ('queued','running')").fetchone()[0]
                if active + len(stock_ids) > self.limit or self._queue.qsize() + len(stock_ids) > self.limit:
                    raise QueueFull(f'分析队列已满（上限 {self.limit}），请稍后重试')
                placeholders = ','.join('?' for _ in stock_ids)
                rows = conn.execute(f'SELECT * FROM stocks WHERE id IN ({placeholders})',stock_ids).fetchall()
                by_id = {row['id']:row for row in rows}
                if len(by_id) != len(stock_ids):
                    raise LookupError('部分股票不存在')
                duplicate = conn.execute(f"SELECT stock_id FROM analysis_tasks WHERE state IN ('queued','running') AND stock_id IN ({placeholders})",stock_ids).fetchone()
                if duplicate:
                    raise TaskConflict('该股票已有排队或运行中的分析任务')
                batch_id = str(uuid.uuid4())
                now = datetime.now().isoformat()
                tasks = []
                from web.services.two_layer_scan import research_task
                research=research_task(conn,{'scan_run_id':scan_run_id})
                for stock_id in stock_ids:
                    row = by_id[stock_id]
                    if row['is_gt_sample'] and self.analyze is None:
                        from web.services.gt_replay import replay_availability
                        available, reason = replay_availability(dict(row), db_path=self.db_path)
                        if not available:
                            raise TaskConflict(reason)
                    from web.services.security_status import require_analysis
                    try:require_analysis(conn,row,purpose)
                    except ValueError as exc:raise TaskConflict(str(exc))
                    if row['end_date'] is None and row['monitoring_state'] in ('paused','archived'):
                        raise TaskConflict('品种已停用，无法分析')
                    if purpose == 'scan' and (row['monitoring_state'] != 'enabled' or row['end_date'] is not None):
                        raise TaskConflict('品种未启用，无法扫描')
                    # An analyzed GT is anchored to its actual final candle; the
                    # original request date remains only a legacy record identifier.
                    data_cutoff = row['end_date']
                    if (row['is_gt_sample'] or data_cutoff is not None) and row['kline_end_time']:
                        from web.routes.labels import snapshot_cutoff
                        data_cutoff = snapshot_cutoff(row['market'], row['kline_end_time'])
                    task_id = str(uuid.uuid4())
                    conn.execute("""INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,end_date,state,with_fundamentals,created_at,purpose,scan_run_id,data_cutoff)
                        VALUES (?,?,?,?,?,'queued',?,?,?,?,?)""",(task_id,batch_id,stock_id,row['symbol'],row['end_date'],int(with_fundamentals),now,purpose,scan_run_id,data_cutoff))
                    if purpose == 'scan' and scan_run_id:
                        layer_row=conn.execute('SELECT layer FROM scan_run_layers WHERE run_id=?',(scan_run_id,)).fetchone()
                        if layer_row and layer_row[0] in ('daily','focus','attention'):
                            from web.services.scan_context import snapshot
                            snapshot(conn,task_id,scan_run_id)
                    if not research:
                        conn.execute("UPDATE stocks SET status='pending',error_message=NULL,analysis_task_id=? WHERE id=?",(task_id,stock_id))
                    tasks.append(task_id)
                conn.commit()
                for task_id in tasks:
                    self._queue.put_nowait(task_id)
                if start_worker:
                    self.start()
                return {'batch_id':batch_id, 'task_ids':tasks, 'total':len(tasks)}
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def cancel(self, stock_id=None):
        conn = self.connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            where = "state IN ('queued','running')"
            params = []
            if stock_id is not None:
                where += ' AND stock_id=?'
                params.append(stock_id)
            rows = conn.execute('SELECT id,stock_id FROM analysis_tasks WHERE '+where,params).fetchall()
            now = datetime.now().isoformat()
            for row in rows:
                conn.execute("UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message='用户取消' WHERE id=?",(now,row['id']))
                conn.execute("UPDATE stocks SET status='error',error_message='用户取消',analysis_task_id=NULL WHERE id=? AND analysis_task_id=?",(row['stock_id'],row['id']))
            conn.commit()
            return len(rows)
        finally:
            conn.close()

    def recover_interrupted(self):
        conn = self.connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            now = datetime.now().isoformat()
            rows = conn.execute("SELECT id,stock_id FROM analysis_tasks WHERE state IN ('queued','running')").fetchall()
            for row in rows:
                conn.execute("UPDATE analysis_tasks SET state='interrupted',finished_at=?,error_message='服务重启，分析已中断，请重新提交' WHERE id=?",(now,row['id']))
                conn.execute("UPDATE stocks SET status='error',error_message='服务重启，分析已中断，请重新提交',analysis_task_id=NULL WHERE id=? AND analysis_task_id=?",(row['stock_id'],row['id']))
            # Migrate old in-memory analysis states without disturbing unsubmitted pending records.
            conn.execute("UPDATE stocks SET status='error',error_message='服务重启，分析已中断，请重新提交',analysis_task_id=NULL WHERE status='analyzing'")
            conn.commit()
            return len(rows)
        finally:
            conn.close()

    def _worker(self):
        while not self._stopping.is_set():
            try:
                task_id = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self.run_task(task_id)
            except Exception:
                logger.exception('后台分析任务异常: %s',task_id)
            finally:
                self._queue.task_done()

    def run_task(self, task_id):
        conn = self.connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            task = conn.execute('SELECT * FROM analysis_tasks WHERE id=?',(task_id,)).fetchone()
            if not task or task['state'] != 'queued':
                return
            current = conn.execute('SELECT * FROM stocks WHERE id=?',(task['stock_id'],)).fetchone()
            from web.services.two_layer_scan import research_task
            research=research_task(conn,dict(task))
            if not current or (not research and current['analysis_task_id'] != task_id) or current['end_date'] != task['end_date'] or (research and current['monitoring_state']!='enabled'):
                conn.execute("UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message='记录已修改' WHERE id=?",(datetime.now().isoformat(),task_id))
                conn.commit()
                return
            from web.services.security_status import require_analysis
            try:require_analysis(conn,current,task['purpose'])
            except ValueError as exc:
                conn.execute("UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message=? WHERE id=?",(datetime.now().isoformat(),str(exc),task_id))
                conn.commit();return
            conn.execute("UPDATE analysis_tasks SET state='running',started_at=? WHERE id=?",(datetime.now().isoformat(),task_id))
            conn.execute("UPDATE stocks SET status='analyzing' WHERE id=? AND analysis_task_id=?",(task['stock_id'],task_id))
            conn.commit()
            task = dict(task)
        finally:
            conn.close()
        try:
            data_cutoff=task.get('data_cutoff') or task['end_date']
            if task['with_fundamentals'] and not current['is_gt_sample']:
                try:
                    if self.fundamentals:
                        self.fundamentals(task['stock_id'])
                    else:
                        from web.services.fundamentals import refresh_fundamentals
                        refresh_fundamentals(task['stock_id'])
                except Exception:
                    logger.exception('基本面刷新失败: %s',task['symbol'])
            if self._stopping.is_set() or self._state(task_id) != 'running':
                return
            if self.analyze:
                result = self.analyze(task['symbol'], data_cutoff, self.chart_dir)
            elif current['is_gt_sample']:
                from web.services.gt_rating import evaluate, record
                from web.services.gt_rule_versions import read_snapshot
                snapshot = read_snapshot(self.db_path, task['stock_id'])
                reply = evaluate(snapshot)
                conn = self.connection()
                try:
                    with conn:
                        conn.execute('BEGIN IMMEDIATE')
                        if self._stopping.is_set() or self._state(task_id) != 'running':
                            return
                        if read_snapshot(self.db_path, task['stock_id'])['sha256'] != snapshot['sha256']:
                            raise ValueError('评级期间冻结行情已变更')
                        record(self.db_path, task['stock_id'], snapshot, reply, connection=conn)
                        conn.execute("UPDATE analysis_tasks SET state='completed',finished_at=? WHERE id=?",
                                     (datetime.now().isoformat(), task_id))
                        conn.execute("UPDATE stocks SET status='completed',error_message=NULL WHERE id=? AND analysis_task_id=?",
                                     (task['stock_id'], task_id))
                finally:
                    conn.close()
                return
            else:
                from web.services.analysis import analyze_stock
                c=self.connection()
                try:
                    layer=(c.execute("SELECT l.layer,r.source FROM scan_run_layers l LEFT JOIN scan_runs r ON r.id=l.run_id WHERE l.run_id=?",(task.get('scan_run_id'),)).fetchone() if c.execute("SELECT 1 FROM sqlite_master WHERE name='scan_run_layers'").fetchone() else None)
                finally:c.close()
                if layer and layer[0]=='attention':
                    from web.services.normal_scan import analyze
                    from web.services.scan_context import load as load_scan_context
                    context_conn=self.connection()
                    try:context=load_scan_context(context_conn,task['id'])
                    finally:context_conn.close()
                    result=analyze(task['symbol'],data_cutoff,self.chart_dir,context=context)
                elif layer and layer[0] in ('daily','focus'):
                    from web.services.vision_backend import analyze_two_layer
                    from web.services.scan_context import load as load_scan_context
                    context_conn=self.connection()
                    try:context=load_scan_context(context_conn,task['id'])
                    finally:context_conn.close()
                    result=analyze_two_layer(task['symbol'],data_cutoff,self.chart_dir,task_id=task['id'],stage=context['evaluation_stage'],branch=context['branch'],task_context=context,prepare_only=True)
                else:result = analyze_stock(task['symbol'], data_cutoff, self.chart_dir)
            # Cancellation must win even if the provider returns malformed output afterwards.
            if self._stopping.is_set() or self._state(task_id) != 'running':
                return
            result = AnalysisResult.model_validate(result).model_dump()
            if (current['is_gt_sample'] or task['end_date'] is not None) and current['kline_end_time']:
                from web.routes.labels import snapshot_cutoff
                if snapshot_cutoff(current['market'], result['last_data_time']) != data_cutoff:
                    raise ValueError('重新分析的行情时间与GT样本不一致，保留原图表和结果')
            # This worker owns the standard six-grade cache. Intent research uses
            # its independent frozen-input ledger until a mode dispatcher exists.
            if result['mode'] != 'standard':
                raise ValueError('标准分析任务不能发布其他策略模式的结果，请使用独立意图研究入口')
            self._publish(task, result)
            # Optional shadow requests consume this exact committed scan result.
            # Their failure is recorded independently and cannot fail the standard task.
        except Exception as exc:
            self._fail(task, str(exc))
        finally:
            self._sync_projection()
            from web.services.shadow_scans import after_standard
            after_standard(task['id'])

    def _state(self, task_id):
        conn = self.connection()
        try:
            row = conn.execute('SELECT state FROM analysis_tasks WHERE id=?',(task_id,)).fetchone()
            return row['state'] if row else None
        finally:
            conn.close()

    def _publish(self, task, result):
        conn = self.connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            active = conn.execute("SELECT 1 FROM analysis_tasks WHERE id=? AND state='running'",(task['id'],)).fetchone()
            if not active or self._stopping.is_set():
                return
            now = datetime.now().isoformat()
            current = conn.execute('SELECT * FROM stocks WHERE id=?',(task['stock_id'],)).fetchone()
            from web.services.security_status import blocked
            if task['purpose'] == 'scan' and (not current or current['monitoring_state'] != 'enabled' or blocked(conn,task['stock_id'])):
                conn.execute("UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message='品种已停用' WHERE id=?",(now,task['id']))
                conn.commit()
                return
            if current and current['market'] != result['market']:
                raise ValueError('分析结果市场与品种不一致')
            from web.services.two_layer_scan import research_task
            if research_task(conn,task):
                from web.services.opportunities import record_result
                record_result(conn,task,result,self.chart_dir,now)
                conn.execute("UPDATE analysis_tasks SET state='completed',finished_at=?,error_message=NULL WHERE id=?",(now,task['id']))
                conn.commit()
                return
            # Keep an unresolved third-level episode across live reanalyses.
            # Date-specific GT snapshots are independent and never inherit it.
            if current and task['end_date'] is None:
                previous = json.loads(current['score_card_json'] or '{}')
                prior_phase = previous.get('release_phase_evidence') or {}
                previous_review = ((previous.get('decision') or {}).get('analysis') or {}).get('release_review') or {}
                from core.release_evidence import release_review
                prior_qualification=release_review(previous,current['sf_grade'])
                new_qualification=release_review(result['score_card'],result['grades']['sf_grade'])
                if (prior_qualification['required'] and prior_qualification['status']!='verified'
                        and not (new_qualification['required'] and new_qualification['status']=='verified')):
                    # A new input cannot silently erase an unresolved human
                    # release event. Do not copy old intervals as fresh proof.
                    sf=dict(result['score_card'].get('sf_result') or {})
                    sf.update(release_evidence_required=True,release_evidence_reason='此前释放阶段未通过复核，需基于本次冻结输入重新确认')
                    result['score_card']['sf_result']=sf
                    phase=dict(result['score_card'].get('release_phase_evidence') or {})
                    phase['prior_release_review']={'input_sha256':(previous.get('input_evidence') or {}).get('sha256'),
                                                  'status':prior_qualification['status'],'review_id':prior_phase.get('review_id')}
                    result['score_card']['release_phase_evidence']=phase
                    result=AnalysisResult.model_validate(result).model_dump()
                reset_resolved = (current['sf_grade'] == '1st' and previous_review.get('status') == 'verified'
                                  and previous_review.get('reset_required') is True)
                if current['sf_grade'] == '3rd' or (prior_phase.get('reset_required') and not reset_resolved):
                    phase = dict(result['score_card'].get('release_phase_evidence') or {})
                    phase['reset_required'] = True
                    phase['reset_episode_id'] = prior_phase.get('reset_episode_id') or current['analysis_task_id']
                    phase['previous_release_data_time'] = (prior_phase.get('previous_release_data_time')
                        or current['kline_end_time'])
                    result['score_card']['release_phase_evidence'] = phase
                    result = AnalysisResult.model_validate(result).model_dump()
                    if release_review(result['score_card'],result['grades']['sf_grade'])['status']=='verified':
                        from web.services.release_reviews import recompute
                        result=recompute(result)
            if result['grades']['sf_grade'] == '3rd':
                phase = dict(result['score_card'].get('release_phase_evidence') or {})
                phase['reset_required'] = True
                phase.setdefault('reset_episode_id', task['id'])
                phase.setdefault('previous_release_data_time', result['last_data_time'])
                result['score_card']['release_phase_evidence'] = phase
                result = AnalysisResult.model_validate(result).model_dump()
            from web.services.release_reviews import apply_saved_review
            result = apply_saved_review(conn,task['stock_id'],result)
            if result['chart_path']:
                chart = Path(result['chart_path']).resolve()
                if not chart.is_relative_to(Path(self.chart_dir).resolve()) or not chart.is_file():
                    raise ValueError('分析图表不在配置的图表目录中')
                with chart.open('rb') as image:
                    if image.read(8) != b'\x89PNG\r\n\x1a\n':
                        raise ValueError('分析图表必须为有效 PNG 文件')
            score_card = dict(result['score_card'])
            score_card['analysis_metadata'] = {'schema_version':result['schema_version'],'engine':result['engine'],'task_id':task['id'],
                                              'mode':result['mode'],'direction':result['direction']}
            result['score_card']=score_card
            override=conn.execute('SELECT value FROM settings WHERE key=?',('instrument_name_override:'+task['stock_id'],)).fetchone()
            if override:result['symbol_name']=override[0]
            updated = conn.execute("""UPDATE stocks SET status='completed',error_message=NULL,
                symbol_name=CASE WHEN ?='' THEN symbol_name ELSE ? END,market=?,score_card_json=?,chart_path=?,
                dl_grade=?,pt_grade=?,lk_grade=?,sf_grade=?,ty_grade=?,dn_grade=?,conclusion=?,position_size=?,
                analyzed_at=?,updated_at=?,kline_end_time=?,last_price=?
                WHERE id=? AND analysis_task_id=? AND end_date IS ?""",
                (result['symbol_name'],result['symbol_name'],result['market'],json.dumps(score_card,ensure_ascii=False),result['chart_path'],
                 *[result['grades'][dim] for dim in DIMENSIONS],result['conclusion'],result['position_size'],now,now,
                 result['last_data_time'],result['last_price'],task['stock_id'],task['id'],task['end_date'])).rowcount
            if updated:
                from web.services.opportunities import record_result
                record_result(conn,task,result,self.chart_dir,now)
            conn.execute("UPDATE analysis_tasks SET state=?,finished_at=?,error_message=? WHERE id=?",('completed' if updated else 'cancelled',now,None if updated else '记录已修改或删除',task['id']))
            conn.commit()
        finally:
            conn.close()

    def _fail(self, task, message):
        conn = self.connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            updated = conn.execute("UPDATE analysis_tasks SET state='failed',finished_at=?,error_message=? WHERE id=? AND state='running'",(datetime.now().isoformat(),message[:2000],task['id'])).rowcount
            if updated:
                from web.services.opportunities import record_failure
                record_failure(conn,task,message)
                conn.execute("UPDATE stocks SET status='error',error_message=? WHERE id=? AND analysis_task_id=? AND end_date IS ?",(message[:2000],task['stock_id'],task['id'],task['end_date']))
            conn.commit()
        finally:
            conn.close()

    def _sync_projection(self):
        try:
            from web.services.export import sync_csv_projection
            sync_csv_projection(self.db_path,self.csv_path)
        except Exception:
            logger.exception('分析已保存，CSV 投影等待重试')

    def progress(self):
        conn = self.connection()
        try:
            active = conn.execute("SELECT DISTINCT batch_id FROM analysis_tasks WHERE state IN ('queued','running')").fetchall()
            if active:
                batches = [r['batch_id'] for r in active]
            else:
                latest = conn.execute('SELECT batch_id FROM analysis_tasks ORDER BY created_at DESC,rowid DESC LIMIT 1').fetchone()
                batches = [latest['batch_id']] if latest else []
            rows = conn.execute('SELECT state,symbol FROM analysis_tasks WHERE batch_id IN ('+','.join('?' for _ in batches)+')',batches).fetchall() if batches else []
            return {'running':bool(active),'total':len(rows),'completed':sum(r['state'] not in ACTIVE for r in rows),
                    'current_symbol':next((r['symbol'] for r in rows if r['state']=='running'),None),
                    'queued':sum(r['state']=='queued' for r in rows),
                    'failed':sum(r['state'] in ('failed','interrupted') for r in rows),
                    'cancelled':sum(r['state']=='cancelled' for r in rows)}
        finally:
            conn.close()

    def history(self, limit=50):
        conn = self.connection()
        try:
            return [dict(r) for r in conn.execute('SELECT * FROM analysis_tasks ORDER BY created_at DESC,rowid DESC LIMIT ?',(limit,))]
        finally:
            conn.close()

    def shutdown(self):
        self._stopping.set()
        self.recover_interrupted()
        if self._thread:
            self._thread.join(timeout=3)

_manager = None
_manager_lock = threading.Lock()

def get_task_manager():
    global _manager
    with _manager_lock:
        if _manager is None or _manager.db_path != Path(config.DB_PATH):
            if _manager:
                _manager.shutdown()
            _manager = AnalysisTaskManager(config.DB_PATH,config.CHARTS_DIR,config.LABELED_CASES_CSV,config.ANALYSIS_QUEUE_LIMIT)
        return _manager


def shutdown_task_manager():
    global _manager
    with _manager_lock:
        if _manager:
            _manager.shutdown()
            _manager = None
