"""Bind a source-reviewed historical close to an existing GT, retaining history.

Only an exact prefix of the existing immutable hourly data is accepted. A
reviewed close does not establish the original trader's intrabar order time.
The normal analysis task remains responsible for actually recomputing scores.
"""
import copy
import json
import math
from datetime import datetime
from zoneinfo import ZoneInfo

from web.database import get_connection
from web.services.gt_context import _checked_file, digest, save_review
from web.services.gt_inputs import original_evidence


def migrate(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_cutoff_revision_history (
        id TEXT PRIMARY KEY, stock_id TEXT NOT NULL,
        before_stock_json TEXT NOT NULL, before_label_json TEXT NOT NULL,
        before_context_json TEXT NOT NULL, after_input_json TEXT NOT NULL,
        after_context_json TEXT NOT NULL, source_review_sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL)''')


def verifies_revision(stock, original_sha256, current_sha256, db_path=None):
    """Connect immutable import evidence to a chain of exact prefix revisions."""
    conn=get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='gt_cutoff_revision_history'").fetchone():
            return False
        rows=conn.execute('SELECT * FROM gt_cutoff_revision_history WHERE stock_id=?',(stock['id'],)).fetchall()
    finally:conn.close()
    reachable={original_sha256};ends={}
    pending=list(rows)
    while pending:
        changed=False
        for row in list(pending):
            old=json.loads(row['before_stock_json']);before=original_evidence(old)
            if before.get('sha256') not in reachable:continue
            after=json.loads(row['after_input_json']);review=json.loads(row['after_context_json'])
            source=review['source_audit']
            if (old['id']!=stock['id'] or old['symbol']!=stock['symbol'] or old['market']!=stock['market']
                    or digest(after['dataset'])!=after['sha256'] or review['input_sha256']!=after['sha256']
                    or row['source_review_sha256']!=source['sha256']
                    or row['id']!=digest(dict(stock_id=old['id'],before_stock_sha256=digest(old),input_sha256=after['sha256']))):
                return False
            _checked_file(source)
            expected=copy.deepcopy(before['dataset']);count=len(after['dataset']['bars'])
            if not 0<count<len(expected['bars']):return False
            expected.update(bars=expected['bars'][:count],cutoff=after['dataset']['cutoff'])
            if expected!=after['dataset'] or after['dataset']['cutoff']!=after['dataset']['bars'][-1]['time']:
                return False
            reachable.add(after['sha256']);ends[after['sha256']]=after['dataset']['cutoff']
            pending.remove(row);changed=True
        if not changed:break
    return current_sha256 in reachable and ends.get(current_sha256)==stock.get('kline_end_time')


def apply_revision(db_path, review, expected_stock_sha256, expected_label_sha256,
                   expected_context_sha256):
    """Atomic provenance correction; never writes grades or calls an analyzer."""
    conn=get_connection(db_path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT * FROM stocks WHERE id=?', (review['stock_id'],)).fetchone()
        label=conn.execute('SELECT * FROM labels WHERE stock_id=?',(review['stock_id'],)).fetchone()
        current=conn.execute('SELECT * FROM gt_context_reviews WHERE stock_id=?',(review['stock_id'],)).fetchone()
        if not row or not label or not current:
            raise ValueError('缺GT原记录、标注或来源复核，不能重建身份')
        stock=dict(row);label=dict(label);prior=json.loads(current['review_json'])
        if digest(prior)!=current['review_sha256']:
            raise ValueError('原来源复核记录指纹不符')
        if not stock['is_gt_sample'] or prior.get('origin')!='weekly_teacher':
            raise ValueError('只修正已有老师GT；用户基准不受此流程改动')
        if (review.get('schema')!='gt-context-review-v1' or review.get('origin')!='weekly_teacher'
                or review.get('symbol')!=stock['symbol'] or review.get('market')!=stock['market']
                or review.get('direction')!='long' or review.get('direction_status')!='confirmed'
                or review.get('time_status')!='confirmed' or review.get('entry_state')!='closed_bar'
                or review.get('case_scope')!='entry' or review.get('period')!='1h'
                or review.get('bar_time_convention')!='exchange_local_bar_end'
                or review.get('blind_test_ready') is not False
                or review.get('formal_teacher_GT_approved') is not False):
            raise ValueError('只接受有来源的历史收线诊断，不升级交易入口或盲测资格')
        if stock['market'] not in ('cn','us'):
            raise ValueError('尚未核准该市场的交易所时间')
        zone=ZoneInfo('Asia/Shanghai' if stock['market']=='cn' else 'America/New_York')
        stamp=datetime.fromisoformat(review['teacher_decision_time'])
        if stamp.tzinfo is None:
            raise ValueError('来源截止必须明确交易所时区')
        cutoff=stamp.astimezone(zone).replace(tzinfo=None).isoformat(sep=' ',timespec='seconds')
        evidence=original_evidence(stock)
        # A repeated correction must not reset a later successful analysis.
        existing=conn.execute("SELECT 1 FROM sqlite_master WHERE name='gt_cutoff_revision_history'").fetchone()
        if (existing and evidence.get('sha256')==review.get('input_sha256')
                and stock['kline_end_time']==cutoff and stock['end_date']==cutoff
                and prior==review and conn.execute('''SELECT 1 FROM gt_cutoff_revision_history
                  WHERE stock_id=? AND after_context_json=?''',
                  (stock['id'],json.dumps(review,ensure_ascii=False,sort_keys=True))).fetchone()):
            conn.rollback()
            return dict(changed=False,stock_id=stock['id'],cutoff=cutoff,input_sha256=evidence['sha256'])
        if (digest(stock)!=expected_stock_sha256 or digest(label)!=expected_label_sha256
                or digest(prior)!=expected_context_sha256 or digest(prior)!=current['review_sha256']):
            raise ValueError('原记录、人工标注或来源已变化；拒绝覆盖')
        if conn.execute("SELECT 1 FROM analysis_tasks WHERE stock_id=? AND state IN ('queued','running')",(stock['id'],)).fetchone():
            raise ValueError('本例已有分析任务，先等其结束，不改运行中的截止')
        links=[dict(r) for r in conn.execute('''SELECT package_id,case_id,source_package_sha256,source_root
                    FROM gt_teacher_materials WHERE stock_id=? ORDER BY package_id,case_id''',(stock['id'],))]
        expected=[{k:r[k] for k in ('package_id','case_id','source_package_sha256')} for r in links]
        if not expected or review['source_bindings']!=expected:
            raise ValueError('历史时点与原老师包绑定不符')
        for r in links:
            from pathlib import Path
            _checked_file(dict(path=str(Path(r['source_root'])/r['package_id']/'package.json'),sha256=r['source_package_sha256']))
        refs=review.get('decision_evidence') or []
        if not {'decision_frame','teacher_context'} <= {r.get('role') for r in refs}:
            raise ValueError('缺所评K线原帧及老师上下文')
        for ref in refs:_checked_file(ref)
        source=review['source_audit'];_checked_file(source)
        dataset=copy.deepcopy(evidence['dataset'])
        if (dataset.get('period')!='1h' or dataset.get('timezone')!=zone.key
                or dataset.get('bar_time_convention')!='exchange_local_bar_end'):
            raise ValueError('原冻结数据没有可验证的小时收线口径')
        bars=dataset['bars'];times=[datetime.fromisoformat(b['time']) for b in bars]
        if any(t.tzinfo is not None for t in times) or times!=sorted(set(times)):
            raise ValueError('原小时数据时间重复、乱序或含未知时区转换')
        target=datetime.fromisoformat(cutoff)
        selected=[bar for bar,t in zip(bars,times) if t<=target]
        if not selected or datetime.fromisoformat(selected[-1]['time'])!=target or len(selected)>=len(bars):
            raise ValueError('来源截止不是原数据内更早的完整小时，不平移或补造K线')
        dataset.update(bars=selected,cutoff=cutoff)
        prefix=copy.deepcopy(evidence);prefix.update(dataset=dataset,sha256=digest(dataset))
        if prefix['sha256']!=review['input_sha256']:
            raise ValueError('来源指定输入不是原数据的精确前缀')
        from web.services.gt_replay import frozen_frame
        proposed=dict(stock,end_date=cutoff,kline_end_time=cutoff,
                      score_card_json=json.dumps(dict(input_evidence=prefix,gt_cutoff_revision=dict(
                          reanalysis_pending=True,teacher_entry_mode=review.get('teacher_entry_mode'))),ensure_ascii=False))
        frame,_=frozen_frame(proposed,db_path)
        if len(frame)!=len(selected):raise ValueError('修正前缀解码不一致')
        from core.data.fetcher import validate_hourly_data
        cleaned=validate_hourly_data(frame)
        if not cleaned.equals(frame) or any(not math.isfinite(float(value)) for value in frame.to_numpy().flat):
            raise ValueError('冻结前缀含缺失或非有限价格，禁止清洗后冒充原输入')
        migrate(conn)
        revision_id=digest(dict(stock_id=stock['id'],before_stock_sha256=digest(stock),input_sha256=prefix['sha256']))
        now=datetime.now().astimezone().isoformat()
        conn.execute('INSERT INTO gt_cutoff_revision_history VALUES(?,?,?,?,?,?,?,?,?)',
            (revision_id,stock['id'],json.dumps(stock,ensure_ascii=False),json.dumps(label,ensure_ascii=False),
             json.dumps(prior,ensure_ascii=False),json.dumps(prefix,ensure_ascii=False),
             json.dumps(review,ensure_ascii=False,sort_keys=True),source['sha256'],now))
        if review.get('source_price_basis_status') == 'mismatch':
            note = '已绑定所评历史收线；原帧四价与冻结行情不一致，先核对行情口径，禁止重放'
        elif review.get('teacher_entry_mode') != 'standard':
            note = '已绑定所评历史收线；当前入口分支未支持或未确认，不能套用标准模式'
        else:
            note = '已绑定所评历史收线；等待重新分析'
        conn.execute('''UPDATE stocks SET end_date=?,kline_end_time=?,status='pending',error_message=NULL,
          score_card_json=?,chart_path=NULL,dl_grade=NULL,pt_grade=NULL,lk_grade=NULL,sf_grade=NULL,
          ty_grade=NULL,dn_grade=NULL,conclusion=?,position_size=NULL,analyzed_at=NULL,
          analysis_task_id=NULL,updated_at=?,last_price=?,last_price_time=? WHERE id=?''',
          (cutoff,cutoff,proposed['score_card_json'],note,now,selected[-1]['Close'],cutoff,stock['id']))
        save_review(conn,review)
        if dict(conn.execute('SELECT * FROM labels WHERE stock_id=?',(stock['id'],)).fetchone())!=label:
            raise ValueError('时点更正意外改动人工标注，撤回整笔事务')
        conn.commit()
        return dict(changed=True,stock_id=stock['id'],cutoff=cutoff,input_sha256=prefix['sha256'],
                    removed_future_bars=len(bars)-len(selected),revision_id=revision_id)
    except Exception:
        conn.rollback();raise
    finally:conn.close()
