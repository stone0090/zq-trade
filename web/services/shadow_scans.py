"""Opt-in intent shadow dispatcher; standard tasks and caches keep their ownership.

Algorithm observations are development candidates, never teacher labels or entry
qualification. A dual request waits for its exact standard scan result before
freezing intent inputs, so later symbol updates cannot change that discovery.
"""
import hashlib,json,math,uuid,logging
from datetime import datetime
from pathlib import Path
from web import config
from web.database import get_db
from web.services.intent_research import digest,stamp
from web.services.opportunities import expire

POLICY_VERSION='intent-evidence-chain-v4-m35'
logger=logging.getLogger(__name__)

def migrate(c):
    c.executescript('''
    CREATE TABLE IF NOT EXISTS research_scan_dispatches (
      id TEXT PRIMARY KEY, request_key TEXT NOT NULL UNIQUE, request_sha TEXT NOT NULL,
      stock_id TEXT NOT NULL, standard_task_id TEXT, request_json TEXT NOT NULL,
      state TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS research_scan_tasks (
      id TEXT PRIMARY KEY, dispatch_id TEXT NOT NULL REFERENCES research_scan_dispatches(id),
      stock_id TEXT NOT NULL, strategy_mode TEXT NOT NULL DEFAULT 'intent', direction TEXT NOT NULL,
      setup_episode_id TEXT NOT NULL, policy_version TEXT NOT NULL, state TEXT NOT NULL,
      input_json TEXT NOT NULL, input_sha256 TEXT NOT NULL, chart_png BLOB NOT NULL,
      chart_sha256 TEXT NOT NULL, result_id TEXT REFERENCES scan_results(id), error TEXT,
      created_at TEXT NOT NULL, finished_at TEXT,
      UNIQUE(dispatch_id,direction)
    );
    ''')
    columns={r[1] for r in c.execute('PRAGMA table_info(research_scan_tasks)')}
    for name,definition in [('input_version','INTEGER NOT NULL DEFAULT 1'),('model_chart_png','BLOB'),('model_chart_sha256','TEXT')]:
        if name not in columns:c.execute('ALTER TABLE research_scan_tasks ADD COLUMN '+name+' '+definition)

def observations(dataset,market):
    bars=dataset.get('bars') or []
    if not bars:raise ValueError('研究扫描缺少冻结K线')
    cutoff=stamp(dataset['cutoff'],market);previous=None;overlaps=[]
    for i,b in enumerate(bars):
        t=stamp(b['time'],market)
        if b['id']!=i or t>cutoff or (previous is not None and t<=previous):raise ValueError('冻结K线引用或时间顺序无效')
        values=[b[k] for k in ('Open','High','Low','Close')]
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for v in values):raise ValueError('冻结价格无效')
        if b['Low']>min(b['Open'],b['Close']) or b['High']<max(b['Open'],b['Close']):raise ValueError('冻结OHLC范围无效')
        if i:
            lo=max(b['Low'],bars[i-1]['Low']);hi=min(b['High'],bars[i-1]['High'])
            if hi>lo:overlaps.append(dict(bar_ids=[i-1,i],price_low=lo,price_high=hi))
        previous=t
    from core.intent.policy import branch_contracts
    return {'evidence_pipeline':branch_contracts(),'price_range':{'low':min(b['Low'] for b in bars),'high':max(b['High'] for b in bars)},'zero_volume_bar_count':sum(b.get('Volume')==0 for b in bars),'adjacent_price_overlaps':overlaps,'bar_count':len(bars),
            'authority':'algorithm_observation','threshold_source':'engineering heuristic, not teacher qualification',
            'recognition':'unknown','profile_kind':'not_computed','entry_qualification':'unknown',
            'missing':['独立结构人工核验','分支与有效事件人工核验','真实成交价量分布（适用时）','止损及风险资格','老师盲测']}

def _freeze(c,dispatch,source,image):
    body=json.loads(dispatch['request_json']);dataset=source['score_card']['input_evidence']['dataset']
    from web.services.release_reviews import frozen_source
    frozen_source(source['score_card'])
    if not image.startswith(b'\x89PNG\r\n\x1a\n') or len(image)>10_000_000:raise ValueError('冻结发现图表无效')
    for direction in body['directions']:
        tid=str(uuid.uuid4())
        from web.services.shadow_input_v2 import build
        payload,model_png=build(c,dispatch,source,image,task_id=tid,direction=direction,algorithm_version=POLICY_VERSION)
        c.execute('INSERT INTO research_scan_tasks(id,dispatch_id,stock_id,direction,setup_episode_id,policy_version,state,input_json,input_sha256,chart_png,chart_sha256,created_at,input_version,model_chart_png,model_chart_sha256) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (tid,dispatch['id'],dispatch['stock_id'],direction,body['setup_episode_id'],POLICY_VERSION,'queued',json.dumps(payload,ensure_ascii=False),digest(payload),image,hashlib.sha256(image).hexdigest(),datetime.now().isoformat(),2,model_png,hashlib.sha256(model_png).hexdigest()))
    c.execute("UPDATE research_scan_dispatches SET state='frozen' WHERE id=?",(dispatch['id'],))

def submit(body):
    if 'standard' in body['strategy_modes'] and body.get('evaluation_stage') not in ('daily_pool','entry_review'):
        raise ValueError('双模式研究必须明确选择父扫描阶段')
    stock_id=body['stock_id'];now=datetime.now().isoformat();rid=str(uuid.uuid4());sha=digest([body,POLICY_VERSION])
    with get_db() as c:
        migrate(c);c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT * FROM research_scan_dispatches WHERE request_key=?',(body['key'],)).fetchone()
        if old:
            if old['request_sha']!=sha:raise ValueError('幂等键已用于其他扫描请求')
            return view(old['id'],c)
        stock=c.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
        if not stock or stock['end_date'] is not None or stock['monitoring_state']!='enabled':raise ValueError('研究扫描需要启用品种')
        c.execute('INSERT INTO research_scan_dispatches VALUES(?,?,?,?,?,?,?,?,?)',(rid,body['key'],sha,stock_id,None,json.dumps(body),'pending',None,now))
        # Explicit INSERT columns prevent accidental coupling to schema extensions.
    if body.get('parent_result_id'):
        if body['strategy_modes']!=['intent']:raise ValueError('父结果导入仅用于意图研究，不提交新的标准行情')
        try:
            with get_db() as c:
                c.execute('BEGIN IMMEDIATE')
                row=c.execute("SELECT * FROM scan_results WHERE id=? AND stock_id=? AND strategy_mode='standard'",(body['parent_result_id'],stock_id)).fetchone()
                if not row or not row['chart_path']:raise ValueError('缺少本品种的确切标准父结果')
                path=Path(row['chart_path']).resolve()
                if not path.is_relative_to(config.CHARTS_DIR.resolve()) or not path.is_file():raise ValueError('父图表不在配置的冻结图表目录')
                source=json.loads(row['result_json']);source['source_result_id']=row['id']
                dispatch=c.execute('SELECT * FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
                _freeze(c,dispatch,source,path.read_bytes())
            run_dispatch(rid)
        except Exception as exc:
            with get_db() as c:c.execute("UPDATE research_scan_dispatches SET state='failed',error=? WHERE id=?",(str(exc),rid))
            raise
        return view(rid)
    if 'standard' in body['strategy_modes']:
        from web.services.scanner import submit_research_parent
        try:
            batch=submit_research_parent(stock_id,body['evaluation_stage'])
            with get_db() as c:c.execute('UPDATE research_scan_dispatches SET standard_task_id=? WHERE id=?',(batch['task_ids'][0],rid))
            after_standard(batch['task_ids'][0]) # Also catches completion before mapping insertion.
        except Exception as exc:
            with get_db() as c:c.execute("UPDATE research_scan_dispatches SET state='failed',error=? WHERE id=?",(str(exc),rid))
            raise
    else:
        try:
            from web.services.intent_research import capture
            with get_db() as c:
                c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
                evidence,image=capture(c,'instrument',stock_id)
                s=c.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
                _freeze(c,row,dict(score_card=json.loads(s['score_card_json']),market=s['market'],last_data_time=s['kline_end_time'],last_price=s['last_price']),image)
            run_dispatch(rid)
        except Exception as exc:
            with get_db() as c:c.execute("UPDATE research_scan_dispatches SET state='failed',error=? WHERE id=?",(str(exc),rid))
            raise
    return view(rid)

def after_standard(task_id):
    if not config.INTENT_RESEARCH_ENABLED:return
    try:
        with get_db() as c:
            migrate(c);c.execute('BEGIN IMMEDIATE')
            requests=c.execute("SELECT * FROM research_scan_dispatches WHERE standard_task_id=? AND state='pending'",(task_id,)).fetchall()
            task=c.execute('SELECT state,error_message,scan_run_id FROM analysis_tasks WHERE id=?',(task_id,)).fetchone()
            if not task:
                for request in requests:c.execute("UPDATE research_scan_dispatches SET state='failed',error='确切父任务缺失，不回退到品种缓存' WHERE id=?",(request['id'],))
                return
            if task['state'] in ('queued','running'):return
            for request in requests:
                if task['state']!='completed':
                    c.execute("UPDATE research_scan_dispatches SET state='failed',error=? WHERE id=?",(task['error_message'] or task['state'],request['id']));continue
                row=c.execute('SELECT * FROM scan_results WHERE task_id=?',(task_id,)).fetchone()
                if not row or not row['chart_path']:raise ValueError('标准扫描缺少冻结发现图表')
                from web.services.scan_context import load as load_context
                context=load_context(c,task_id)
                layer=c.execute('SELECT layer FROM scan_run_layers WHERE run_id=?',(task['scan_run_id'],)).fetchone()
                expected={'daily':'daily_pool','focus':'entry_review'}.get(layer[0]) if layer else None
                if not expected or context.get('scan_run_id')!=task['scan_run_id'] or context.get('evaluation_stage')!=expected:
                    raise ValueError('父任务缺少匹配的两层范围，旧任务不可补写')
                body=json.loads(request['request_json'])
                if body.get('evaluation_stage')!=expected:raise ValueError('父任务阶段与研究请求不一致')
                source=json.loads(row['result_json']);source['source_result_id']=row['id']
                if source['score_card'].get('scan_task_context')!=context:raise ValueError('父结果与排队范围不一致')
                joint=source['score_card'].get('joint_judgement') or {}
                if not joint.get('input_binding') or not joint.get('artifact_directory'):raise ValueError('父扫描缺少冻结公开输入')
                path=Path(row['chart_path']).resolve()
                if not path.is_relative_to(config.CHARTS_DIR.resolve()) or not path.is_file():raise ValueError('父图表缺少或超出冻结目录')
                _freeze(c,request,source,Path(row['chart_path']).read_bytes())
        for request in requests:run_dispatch(request['id'])
    except Exception as exc:
        logger.exception('意图影子扫描失败，标准结果保留')
        with get_db() as c:c.execute("UPDATE research_scan_dispatches SET state='failed',error=? WHERE standard_task_id=? AND state IN ('pending','frozen')",(str(exc),task_id))

def run_dispatch(rid):
    with get_db() as c:
        request=c.execute('SELECT state FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
        if not request or request['state']!='frozen':return
        ids=[r[0] for r in c.execute("SELECT id FROM research_scan_tasks WHERE dispatch_id=? AND state='queued'",(rid,))]
    for tid in ids:run_task(tid)
    with get_db() as c:
        failed=c.execute("SELECT COUNT(*) FROM research_scan_tasks WHERE dispatch_id=? AND state IN ('failed','cancelled','interrupted')",(rid,)).fetchone()[0]
        c.execute("UPDATE research_scan_dispatches SET state=? WHERE id=? AND state='frozen'",('failed' if failed else 'completed',rid))

def run_task(tid):
    with get_db() as c:
        c.execute('BEGIN IMMEDIATE');task=c.execute('SELECT * FROM research_scan_tasks WHERE id=?',(tid,)).fetchone()
        if not task or task['state']!='queued':return
        c.execute("UPDATE research_scan_tasks SET state='running' WHERE id=?",(tid,));task=dict(task)
    try:
        payload=json.loads(task['input_json'])
        if digest(payload)!=task['input_sha256'] or hashlib.sha256(task['chart_png']).hexdigest()!=task['chart_sha256']:raise ValueError('影子任务冻结输入校验失败')
        if task['policy_version']!=POLICY_VERSION:raise ValueError('算法版本已变化，需要新的研究任务')
        dataset=payload['dataset'];market=payload['market']
        if dataset['symbol']!=payload['symbol'] or dataset['market']!=market:raise ValueError('影子输入品种或市场不一致')
        if stamp(dataset['cutoff'],market)!=stamp(payload['last_data_time'],market) or stamp(dataset['bars'][-1]['time'],market)!=stamp(dataset['cutoff'],market):raise ValueError('冻结输入截止与扫描数据时间不一致')
        v2=None
        if task.get('input_version')==2:
            from web.services.shadow_input_v2 import verify
            v2=verify(task,payload)
            if payload.get('source_result_id'):
                with get_db() as c:
                    parent=c.execute('SELECT result_json,task_id FROM scan_results WHERE id=?',(payload['source_result_id'],)).fetchone()
                    if not parent or digest(json.loads(parent[0]))!=payload['parent_result_sha256'] or parent[1]!=payload['parent_task_id']:raise ValueError('已冻结父结果身份或内容已改变')
                    state=c.execute('SELECT state FROM analysis_tasks WHERE id=?',(payload['parent_task_id'],)).fetchone()
                    if not state or state[0]!='completed':raise ValueError('已冻结父任务已取消/失效')
        features=observations(payload['dataset'],payload['market'])
        from web.services.scan_joint_m35.adapter import evaluate as evaluate_events,evaluate_parent
        features['event_chain']=evaluate_events(payload)
        features['parent_standard_event_chain']=evaluate_parent(payload)
        features['evidence_pipeline']=features['event_chain']['contract']
        from web.services.market_clock import validate_analysis_time
        auction=(payload.get('source_engine') in ('rules-research-closed-bars','rules-completed-bars','vision-rules-v1') and dataset.get('includes_closing_auction') is True and dataset.get('bar_time_convention')=='completed_bar_end_exchange_local')
        session=validate_analysis_time(payload['market'],payload['last_data_time'],include_hk_auction=auction)
        kind='research_candidate' if features['event_chain']['code_validation']=='met' else 'research_review'
        result_id=str(uuid.uuid4());now=datetime.now().isoformat()
        chart=config.CHARTS_DIR/('shadow_'+result_id+'.png');chart.write_bytes(task['chart_png'])
        result={'mode':'intent','direction':task['direction'],'market':payload['market'],'last_data_time':payload['last_data_time'],'last_price':payload['last_price'],
            'engine':POLICY_VERSION,'schema_version':1,'grades':{},'score_card':{'input_evidence':{'dataset':payload['dataset'],'sha256':payload['source_input_sha256']},
            'analysis_metadata':{'mode':'intent','direction':task['direction'],'task_id':tid,'engine':POLICY_VERSION}},
            'observations':features,'scan_mode':session,'market_session_mode':session,'classification':kind,
            'conclusion':'冻结事件几何核验：'+features['event_chain']['code_validation']+'；规则语义与入场资格待核','decision':{'alert':{'eligible':False}},'setup_episode_id':task['setup_episode_id']}
        if v2 is not None:
            result['score_card']['research_input_v2']=v2
            result['score_card']['source_binding']={k:payload.get(k) for k in ('source_result_id','parent_task_id','parent_model_input_sha256','source_input_sha256','original_chart_sha256','model_chart_sha256','evaluation_cutoff','bar_cutoff','branch','task_context','parent_scope_context','market_data_provenance')}
        with get_db() as c:
            c.execute('BEGIN IMMEDIATE');stock=c.execute('SELECT monitoring_state FROM stocks WHERE id=?',(task['stock_id'],)).fetchone()
            if not stock or stock['monitoring_state']!='enabled':raise ValueError('品种已停用')
            current=c.execute('SELECT state FROM research_scan_tasks WHERE id=?',(tid,)).fetchone()
            request=c.execute('SELECT state FROM research_scan_dispatches WHERE id=?',(task['dispatch_id'],)).fetchone()
            if not current or current[0]!='running' or not request or request[0]!='frozen':raise ValueError('影子任务或分发已取消/失效')
            if payload.get('input_version')=='shadow-research-input-v2' and payload.get('parent_task_id'):
                parent_state=c.execute('SELECT state FROM analysis_tasks WHERE id=?',(payload['parent_task_id'],)).fetchone()
                if not parent_state or parent_state[0]!='completed':raise ValueError('父任务发布前已取消/失效')
            c.execute('INSERT INTO scan_results(id,stock_id,task_id,symbol,market,classification,data_time,price,engine,schema_version,result_json,chart_path,created_at,strategy_mode,setup_episode_id,policy_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (result_id,task['stock_id'],tid,payload['symbol'],payload['market'],kind,payload['last_data_time'],payload['last_price'],POLICY_VERSION,1,json.dumps(result,ensure_ascii=False),str(chart),now,'intent',task['setup_episode_id'],POLICY_VERSION))
            active=c.execute("SELECT * FROM opportunities WHERE stock_id=? AND strategy_mode='intent' AND direction=? AND setup_episode_id=? AND active=1",(task['stock_id'],task['direction'],task['setup_episode_id'])).fetchone()
            if kind=='none':expire(c,task['stock_id'],now,strategy_mode='intent',direction=task['direction'],setup_episode_id=task['setup_episode_id'])
            elif active:
                c.execute("UPDATE opportunities SET latest_result_id=?,last_seen_at=?,validity='unknown',policy_version=? WHERE id=?",(result_id,now,POLICY_VERSION,active['id']))
            else:
                oid=str(uuid.uuid4());fingerprint=digest([task['stock_id'],'intent',task['direction'],task['setup_episode_id']])
                c.execute('INSERT INTO opportunities(id,stock_id,symbol,market,direction,fingerprint,result_id,latest_result_id,created_at,last_seen_at,validity,strategy_mode,setup_episode_id,policy_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (oid,task['stock_id'],payload['symbol'],payload['market'],task['direction'],fingerprint,result_id,result_id,now,now,'unknown','intent',task['setup_episode_id'],POLICY_VERSION))
            # No stock cache mutation and no notification_outbox row in this path.
            c.execute("UPDATE research_scan_tasks SET state='completed',result_id=?,finished_at=? WHERE id=?",(result_id,now,tid))
    except Exception as exc:
        with get_db() as c:
            c.execute("UPDATE research_scan_tasks SET state='failed',error=?,finished_at=? WHERE id=? AND state='running'",(str(exc),datetime.now().isoformat(),tid))
            c.execute("UPDATE opportunities SET validity='unknown' WHERE stock_id=? AND strategy_mode='intent' AND direction=? AND setup_episode_id=? AND active=1",(task['stock_id'],task['direction'],task['setup_episode_id']))

def view(rid,c=None):
    if c is None:
        with get_db() as conn:
            request=conn.execute('SELECT state,standard_task_id FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
        if request and request['state']=='pending' and request['standard_task_id']:
            after_standard(request['standard_task_id'])
        with get_db() as conn:return view(rid,conn)
    row=c.execute('SELECT * FROM research_scan_dispatches WHERE id=?',(rid,)).fetchone()
    if not row:raise ValueError('研究扫描请求不存在')
    tasks=[dict(r) for r in c.execute('SELECT id,strategy_mode,direction,setup_episode_id,policy_version,state,input_sha256,chart_sha256,result_id,error,created_at,finished_at,input_version,model_chart_sha256 FROM research_scan_tasks WHERE dispatch_id=? ORDER BY direction',(rid,))]
    return dict(row)|{'tasks':tasks,'entry_eligible':False}

def recover_interrupted():
    if not config.INTENT_RESEARCH_ENABLED:return
    with get_db() as c:
        migrate(c)
        c.execute("UPDATE research_scan_tasks SET state='interrupted',error='服务重启，需新建研究扫描',finished_at=? WHERE state IN ('queued','running')",(datetime.now().isoformat(),))
        c.execute("UPDATE research_scan_dispatches SET state='failed',error='服务重启，需新建研究扫描' WHERE state IN ('pending','frozen')")
