"""User-selected analysis cutoff, independent of teacher source certification."""
import copy
import hashlib
import json
import uuid
from datetime import datetime

from web.database import get_db
from web.services.gt_inputs import original_evidence


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _input_at(stock, cutoff, historical):
    import pandas as pd
    from core.data.fetcher import _cache_path, load_from_csv, fetch_kline_smart, validate_hourly_data
    target=pd.Timestamp(cutoff)
    # A weekend/holiday does not require a network refresh when saved data
    # already reaches the last exchange session. The selection still uses
    # actual bar timestamps, never a manufactured calendar timestamp.
    coverage=target
    try:
        from web.services.market_clock import calendar
        cal=calendar(stock['market'],target.year)
        minute=target.tz_localize(cal.tz).tz_convert('UTC')
        pos=cal.minutes.searchsorted(minute,side='right')-1
        if pos>=0:
            coverage=min(target,(cal.minutes[pos]+pd.Timedelta(minutes=1)).tz_convert(cal.tz).tz_localize(None))
    except (ValueError, KeyError, ImportError):
        pass
    available=[]
    for source in [original_evidence(stock),*historical]:
        data=source.get('dataset') or {}
        if data.get('period')!='1h' or data.get('symbol')!=stock['symbol'] or data.get('market')!=stock['market']:
            continue
        if digest(data)!=source.get('sha256'):
            raise ValueError('历史行情校验失败，未修改样本')
        bars=[b for b in data['bars'] if pd.Timestamp(b['time'])<=target]
        if len(bars)>=30:
            new=copy.deepcopy(source);new['dataset'].update(bars=bars,cutoff=bars[-1]['time'])
            new['sha256']=digest(new['dataset'])
            available.append((pd.Timestamp(bars[-1]['time']),new))
            if pd.Timestamp(data['bars'][-1]['time'])>=coverage:
                return new
    def from_frame(frame):
        frame=validate_hourly_data(frame)
        frame=frame.loc[frame.index<=target].tail(500)
        if len(frame)<30:return None
        actual=str(frame.index[-1])
        dataset=dict(schema_version=1,symbol=stock['symbol'],market=stock['market'],period='1h',
            bar_time_convention='provider_hourly_timestamp',cutoff=actual,
            bars=[dict(id=i,time=str(t),**{k:float(row[k]) for k in ['Open','High','Low','Close','Volume']}) for i,(t,row) in enumerate(frame.iterrows())])
        return dict(dataset=dataset,sha256=digest(dataset),historical_source=dict(kind='user_selected_market_time',teacher_time_certified=False))
    cache=_cache_path(stock['symbol'])
    if cache.is_file():
        try:
            frame=load_from_csv(str(cache));new=from_frame(frame)
            if new:
                available.append((pd.Timestamp(new['dataset']['cutoff']),new))
                if frame.index[-1]>=coverage:
                    return max(available,key=lambda pair:pair[0])[1]
        except ValueError:
            pass
    try:
        new=from_frame(fetch_kline_smart(stock['symbol'],end_date=cutoff,bars=500))
        if new:available.append((pd.Timestamp(new['dataset']['cutoff']),new))
    except (ValueError,OSError):
        if not available:raise ValueError('指定时间之前没有足够的可用小时K线，原结果保留')
    if not available:
        raise ValueError('指定时间之前没有足够的可用小时K线，原结果保留')
    return max(available,key=lambda pair:pair[0])[1]


def change_market_time(stock_id, cutoff):
    if len(cutoff)<=10:
        raise ValueError('请选择完整的行情日期和时间（交易所当地时间）')
    cutoff=datetime.fromisoformat(cutoff).isoformat(sep=' ',timespec='seconds')
    with get_db() as conn:
        row=conn.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
        if not row:raise LookupError('样本不存在')
        stock=dict(row)
        if not stock['is_gt_sample']:raise ValueError('请在GT样本中修改历史行情时间')
        if conn.execute("SELECT 1 FROM analysis_tasks WHERE stock_id=? AND state IN ('queued','running')",(stock_id,)).fetchone():
            raise ValueError('本例正在分析，请完成或停止分析后修改行情时间')
        if cutoff==stock['kline_end_time'] and cutoff==stock['end_date']:
            return dict(changed=False,cutoff=cutoff)
        conn.execute('''CREATE TABLE IF NOT EXISTS stock_market_time_revisions (
            id TEXT PRIMARY KEY,stock_id TEXT NOT NULL,before_stock_json TEXT NOT NULL,
            before_label_json TEXT NOT NULL,after_input_json TEXT NOT NULL,created_at TEXT NOT NULL)''')
        history=conn.execute('SELECT before_stock_json,after_input_json FROM stock_market_time_revisions WHERE stock_id=? ORDER BY created_at DESC',(stock_id,)).fetchall()
        historical=[]
        for h in history:
            after=json.loads(h['after_input_json']);after.pop('requested_market_time',None)
            historical.extend([original_evidence(json.loads(h['before_stock_json'])),after])
    requested_cutoff=cutoff
    evidence=_input_at(stock,cutoff,historical)
    cutoff=datetime.fromisoformat(evidence['dataset']['cutoff']).isoformat(sep=' ',timespec='seconds')
    adjusted=cutoff!=requested_cutoff
    if cutoff==stock['kline_end_time'] and cutoff==stock['end_date']:
        return dict(changed=False,cutoff=cutoff,requested_cutoff=requested_cutoff,adjusted=adjusted)
    # Decode the exact saved input before invalidating the current result.
    from web.services.gt_replay import frozen_frame
    pending=dict(input_evidence=evidence,user_market_time_revision=dict(requested_cutoff=requested_cutoff,actual_cutoff=cutoff))
    proposed=dict(stock,end_date=cutoff,kline_end_time=cutoff,score_card_json=json.dumps(pending,ensure_ascii=False))
    frozen_frame(proposed)
    now=datetime.now().isoformat();revision_id=uuid.uuid4().hex
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        latest=conn.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
        if not latest or dict(latest)!=stock:raise ValueError('样本已发生变化，请刷新后重试')
        if conn.execute("SELECT 1 FROM analysis_tasks WHERE stock_id=? AND state IN ('queued','running')",(stock_id,)).fetchone():
            raise ValueError('本例正在分析，请完成或停止分析后修改行情时间')
        label=conn.execute('SELECT * FROM labels WHERE stock_id=?',(stock_id,)).fetchone()
        conn.execute('INSERT INTO stock_market_time_revisions(id,stock_id,before_stock_json,before_label_json,after_input_json,created_at) VALUES(?,?,?,?,?,?)',(revision_id,stock_id,json.dumps(stock,ensure_ascii=False),json.dumps(dict(label) if label else None,ensure_ascii=False),json.dumps(dict(evidence,requested_market_time=requested_cutoff),ensure_ascii=False),now))
        conn.execute('''UPDATE stocks SET end_date=?,kline_end_time=?,score_card_json=?,chart_path=NULL,
            status='pending',analysis_task_id=NULL,error_message=NULL,dl_grade=NULL,pt_grade=NULL,lk_grade=NULL,
            sf_grade=NULL,ty_grade=NULL,dn_grade=NULL,conclusion=NULL,position_size=NULL,analyzed_at=NULL,
            last_price=?,last_price_time=?,updated_at=? WHERE id=?''',
            (cutoff,cutoff,proposed['score_card_json'],evidence['dataset']['bars'][-1]['Close'],cutoff,now,stock_id))
    return dict(changed=True,cutoff=cutoff,requested_cutoff=requested_cutoff,adjusted=adjusted,revision_id=revision_id)
