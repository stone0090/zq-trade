"""Evidence and alert intent are committed together; paper trading is not involved."""
import hashlib
import json
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from core.decision import decision_for_result, resolve_analysis_direction


def classification(result):
    kind = decision_for_result(result)['alert']['classification']
    if kind == 'trade' and result.get('engine') == 'vision-rules-v1' and result.get('score_card', {}).get('model_judgement_verified') is not True:
        return 'candidate'
    return kind


def expire(conn, stock_id, now, validity='expired', *, strategy_mode=None, direction=None, setup_episode_id=None):
    where='stock_id=? AND active=1';args=[stock_id]
    for field,value in (('strategy_mode',strategy_mode),('direction',direction),('setup_episode_id',setup_episode_id)):
        if value is not None:where+=' AND '+field+'=?';args.append(value)
    conn.execute('UPDATE opportunities SET active=0,validity=?,expired_at=? WHERE '+where, [validity,now,*args])
    conn.execute("""UPDATE notification_outbox SET state='cancelled',last_error='机会已失效或品种已停用'
        WHERE state IN ('pending','failed','blocked') AND opportunity_id IN
        (SELECT id FROM opportunities WHERE stock_id=? AND active=0)""",(stock_id,))


def record_result(conn, task, result, chart_dir, now=None, *, visual_review=False):
    now = now or datetime.now().isoformat()
    from web.services.two_layer_scan import research_task
    research=research_task(conn,task)
    stock = conn.execute('SELECT * FROM stocks WHERE id=?',(task['stock_id'],)).fetchone()
    from web.services.security_status import blocked
    if blocked(conn,task['stock_id']) or not stock or stock['end_date'] is not None or stock['monitoring_state'] != 'enabled':
        return
    direction = resolve_analysis_direction(result)
    card=result.get('score_card') or {}
    unresolved=(result.get('direction')=='unknown' and card.get('analysis_direction')=='unknown'
                and (card.get('direction_resolution') or {}).get('version')=='observed-DN-direction-v1'
                and (card.get('direction_resolution') or {}).get('status')=='not_observed')
    if direction not in ('long','short') and not unresolved:
        raise ValueError('机会结果缺少明确且一致的方向，不能默认做多')
    from web.services.market_clock import validate_analysis_time
    provenance=result.get('score_card',{}).get('market_data_provenance',{})
    auction=result.get('engine') in ('rules-research-closed-bars','rules-completed-bars','vision-rules-v1') and provenance.get('includes_closing_auction') is True
    if card.get('scan_execution_policy') in ('attention-v3','attention-v4'):
        from web.services.normal_quotes import analysis_mode
        mode=analysis_mode(stock['market'],result['last_data_time'])
    else:mode = validate_analysis_time(stock['market'], result['last_data_time'],include_hk_auction=auction)
    if result.get('refresh_failed') and mode == 'live':
        raise ValueError('行情刷新失败，暂不使用缓存生成机会')
    result = dict(result, scan_mode=mode, usage='research' if research else 'normal_scan')
    from web.services.opportunity_horizon import attention_review,next_due
    attention=attention_review(result['grades'],result.get('score_card'))
    result['score_card']={**result.get('score_card',{}),'attention_review':attention}
    horizon,reason=attention['horizon'],attention['reason']
    validity = 'active' if mode == 'live' else 'unknown'
    closed_reason = '休市分析已完成，等待开市后实时扫描确认'
    kind = classification(result)
    result_id = str(uuid.uuid4())
    fingerprint = hashlib.sha256(json.dumps([result['engine'],result['schema_version'],direction,
        result.get('opportunity_key') or 'continuous-rule-setup'],ensure_ascii=False).encode()).hexdigest()
    strategy=result.get('mode','standard')
    if strategy!='standard':raise ValueError('非标准模式须使用独立研究扫描分发')
    episode=result.get('opportunity_key') or 'continuous-rule-setup'
    from core.decision import STRATEGY_VERSION,STANDARD_ANALYSIS_VERSION
    policy=STRATEGY_VERSION+':'+STANDARD_ANALYSIS_VERSION
    active = conn.execute('SELECT * FROM opportunities WHERE stock_id=? AND strategy_mode=? AND direction=? AND active=1',(stock['id'],strategy,direction)).fetchone()
    snapshot = None
    if kind == 'trade':
        if not result['chart_path']:
            raise ValueError('交易机会缺少图表，暂不发送提醒')
        # Freeze only the first discovery; ongoing checks update latest evidence without duplicating images.
    if result.get('chart_path'):
        snapshot = str(Path(chart_dir) / f'opportunity_{result_id}.png')
        shutil.copy2(result['chart_path'], snapshot)
    identity=task.get('visual_identity') if visual_review else None
    if visual_review and not identity:
        raise ValueError('视觉结果缺少独立请求身份')
    evidence_task_id=('visual:'+identity['id']+':'+identity['request_id']) if identity else task['id']
    conn.execute("""INSERT INTO scan_results(id,stock_id,task_id,symbol,market,classification,data_time,price,
        engine,schema_version,result_json,chart_path,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (result_id,stock['id'],evidence_task_id,stock['symbol'],stock['market'],kind,result['last_data_time'],result['last_price'],
         result['engine'],result['schema_version'],json.dumps(result,ensure_ascii=False),snapshot,now))
    conn.execute('UPDATE scan_results SET strategy_mode=?,setup_episode_id=?,policy_version=? WHERE id=?',(strategy,episode,policy,result_id))
    if identity:
        conn.execute('UPDATE scan_results SET parent_task_id=?,data_result_id=?,visual_job_id=?,request_id=?,attempt_sha=? WHERE id=?',
            (identity['parent_task_id'],identity['result_id'],identity['id'],identity['request_id'],identity['attempt_sha'],result_id))
    next_time=next_due(stock['market'],horizon,now)
    window_start=deadline=None
    if horizon!='soon':
        from web.services.premarket_schedule import following_plan,local_db
        plan=following_plan(stock['market'],horizon,now)
        window_start=local_db(plan['start']);deadline=local_db(plan['deadline'])
    if not visual_review and not research:
        conn.execute("""UPDATE stocks SET scan_classification=?,last_scan_success_at=?,next_scan_at=?,
            scan_failures=0,scan_error=NULL,opportunity_horizon=?,opportunity_reason=?,horizon_version='attention-v4',scan_window_start_at=?,scan_deadline_at=? WHERE id=?""",(kind,now,next_time,horizon,reason,window_start,deadline,stock['id']))
    from web.services.two_layer_scan import record as record_layer
    if research:
        # Preserve source/stage-bound evidence for research consumers, but no
        # normal cache, current pool, visual queue, opportunity, or outbox writes.
        record_layer(conn,task,result_id,result,now)
        return
    if visual_review:
        row=conn.execute('SELECT layer FROM scan_run_layers WHERE run_id=?',(task.get('scan_run_id'),)).fetchone()
        layer=row[0] if row else 'legacy'
        if layer=='daily':record_layer(conn,task,result_id,result,now)
        else:
            from web.services.scan_conditions import save
            save(conn,task,result_id,result,layer,now)
    else:
        layer=record_layer(conn,task,result_id,result,now)
        joint=result.get('score_card',{}).get('joint_judgement',{})
        if any(i.get('code')=='visual_review_pending' for i in joint.get('issues',[])):
            from web.services.visual_jobs import enqueue
            enqueue(conn,task,result_id,result,now)
    if layer=='daily':
        # Next-session selection cannot invalidate current-session evidence.
        # Current focus checks and independent expiry paths own that lifecycle.
        return
    if unresolved:
        conn.execute("UPDATE opportunities SET validity='unknown' WHERE stock_id=? AND active=1",(stock['id'],))
        conn.execute("UPDATE notification_outbox SET state='blocked',last_error='当前DN方向尚未形成，等待新扫描' WHERE state IN ('pending','failed','blocked') AND opportunity_id IN (SELECT id FROM opportunities WHERE stock_id=? AND active=1)",(stock['id'],))
        return
    joint=result.get('score_card',{}).get('joint_judgement')
    if joint is not None and joint.get('decision')=='UNKNOWN':
        conn.execute("UPDATE opportunities SET validity='unknown' WHERE stock_id=? AND active=1",(stock['id'],))
        conn.execute("""UPDATE notification_outbox SET state='blocked',last_error='数据已准备，等待新的视觉及资格复核'
            WHERE state IN ('pending','failed','blocked') AND opportunity_id IN
            (SELECT id FROM opportunities WHERE stock_id=? AND active=1)""",(stock['id'],))
        return
    if kind != 'trade':
        expire(conn,stock['id'],now,strategy_mode=strategy,direction=direction)
        return
    if active and active['fingerprint'] == fingerprint:
        conn.execute("UPDATE opportunities SET validity=?,last_seen_at=?,latest_result_id=?,policy_version=?,setup_episode_id=? WHERE id=?",(validity,now,result_id,policy,episode,active['id']))
        if mode == 'closed':
            conn.execute("UPDATE notification_outbox SET state='blocked',last_error=? WHERE opportunity_id=? AND state IN ('pending','failed','blocked')",(closed_reason,active['id']))
            return
        # Resume delivery of an alert which was deferred while its data was uncertain.
        from web.services.runtime_settings import integer
        conn.execute("UPDATE notification_outbox SET state=CASE WHEN attempts>=? THEN 'failed' ELSE 'pending' END,next_attempt_at=?,last_error=NULL WHERE opportunity_id=? AND state='blocked'",(integer(conn,'notify_max_attempts'),now,active['id']))
        return
    expire(conn,stock['id'],now,strategy_mode=strategy,direction=direction)
    opportunity_id = str(uuid.uuid4())
    conn.execute("""INSERT INTO opportunities(id,stock_id,symbol,market,direction,fingerprint,result_id,
        latest_result_id,created_at,last_seen_at,validity) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (opportunity_id,stock['id'],stock['symbol'],stock['market'],direction,fingerprint,result_id,result_id,now,now,validity))
    conn.execute('UPDATE opportunities SET strategy_mode=?,setup_episode_id=?,policy_version=? WHERE id=?',(strategy,episode,policy,opportunity_id))
    conn.execute("INSERT INTO notification_outbox(id,opportunity_id,next_attempt_at,created_at,state,last_error) VALUES (?,?,?,?,?,?)",
        (str(uuid.uuid4()),opportunity_id,now,now,'pending' if mode == 'live' else 'blocked',None if mode == 'live' else closed_reason))


def _attention_stale_retry(row, error, now, retry):
    from web.services import premarket_schedule as schedule
    from web.services.research_quotes import STALE_HOUR_PREFIX
    if row['opportunity_horizon']=='soon' or not error.startswith(STALE_HOUR_PREFIX):
        return error,retry
    try:
        window=schedule.next_window(row['market'],now)
        if not window['start']<=schedule.aware(now)<window['deadline']:
            return error,retry
        # Only active attention failures carry this window identity across restarts.
        evidence=error+schedule.STALE_WINDOW+window['session']
        previous=(row['scan_error'] or '').partition(schedule.STALE_BACKOFF)[0]
        if previous!=evidence:
            return evidence,retry
        following=schedule.following_plan(row['market'],'week',now)
        due=schedule.local_db(following['start'])
    except Exception:
        # A calendar failure must not abort the failure transaction.
        return error,retry
    return evidence+schedule.STALE_BACKOFF+due,due


def record_failure(conn, task, error):
    from web.services.two_layer_scan import research_task
    if research_task(conn,task):
        from web.services.two_layer_scan import failure
        failure(conn,task,error)
        return
    row = conn.execute('SELECT monitoring_state,market,opportunity_horizon,scan_failures,scan_error FROM stocks WHERE id=?',
                       (task['stock_id'],)).fetchone()
    if not row or row['monitoring_state'] != 'enabled':
        return
    # Daily batch failures have their own retry ledger. They do not describe
    # the validity of the currently observed session or its focus schedule.
    layer=None
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='scan_run_layers'").fetchone():
        layer=conn.execute('SELECT layer FROM scan_run_layers WHERE run_id=?',(task.get('scan_run_id'),)).fetchone()
        if layer and layer['layer']=='daily':
            from web.services.two_layer_scan import failure as layer_failure
            layer_failure(conn,task,error)
            return
    failures = row['scan_failures']+1
    now=datetime.now()
    retry = (now+timedelta(minutes=min(60,2**min(failures,6)))).isoformat()
    if layer and layer['layer']=='attention':
        error,retry=_attention_stale_retry(row,error,now,retry)
    conn.execute('UPDATE stocks SET scan_failures=?,scan_error=?,next_scan_at=? WHERE id=?',(failures,error[:2000],retry,task['stock_id']))
    conn.execute("UPDATE opportunities SET validity='unknown' WHERE stock_id=? AND strategy_mode='standard' AND active=1",(task['stock_id'],))
    conn.execute("""UPDATE notification_outbox SET state='blocked',last_error='最新扫描失败，等待有效数据'
        WHERE state IN ('pending','failed') AND opportunity_id IN
        (SELECT id FROM opportunities WHERE stock_id=? AND strategy_mode='standard' AND active=1)""",(task['stock_id'],))

    from web.services.two_layer_scan import failure as layer_failure
    layer_failure(conn,task,error)


def mark_stale_opportunities():
    """Successful past scans do not imply that a signal is still fresh today."""
    from web.database import get_db
    from web.services.market_clock import validate_data_time
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        rows=conn.execute("""SELECT o.id,o.stock_id,o.market,r.data_time FROM opportunities o
            JOIN scan_results r ON r.id=o.latest_result_id WHERE o.active=1 AND o.validity='active'""").fetchall()
        for row in rows:
            try:validate_data_time(row['market'],row['data_time'])
            except ValueError:
                conn.execute("UPDATE opportunities SET validity='unknown' WHERE id=?",(row['id'],))
                conn.execute("UPDATE notification_outbox SET state='blocked',last_error='行情已过期，等待重新扫描' WHERE opportunity_id=? AND state IN ('pending','failed')",(row['id'],))
