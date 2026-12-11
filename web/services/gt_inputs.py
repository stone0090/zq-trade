"""Prepare verified historical hourly input on the existing GT record."""
import hashlib
import json
import uuid
from datetime import datetime
from web import config
from contextlib import contextmanager
from web.database import get_connection


@contextmanager
def input_db(db_path=None):
    conn=get_connection(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def migrate(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_analysis_inputs (
        stock_id TEXT PRIMARY KEY REFERENCES stocks(id) ON DELETE CASCADE,
        cutoff TEXT NOT NULL, original_sha256 TEXT,
        evidence_json TEXT NOT NULL, original_record_json TEXT NOT NULL,
        created_at TEXT NOT NULL)''')


def original_evidence(stock):
    evidence=(json.loads(stock.get('score_card_json') or '{}').get('input_evidence') or {})
    dataset=evidence.get('dataset')
    if dataset is not None:
        if not isinstance(dataset,dict) or hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()!=evidence.get('sha256'):
            raise ValueError('冻结行情校验失败，保留原图和结果')
        if dataset.get('symbol')!=stock['symbol'] or dataset.get('market')!=stock['market']:
            raise ValueError('冻结行情与当前样本不一致')
    return evidence


def preparation_availability(stock, db_path=None):
    try:
        original_evidence(stock)
        if stock.get('is_gt_sample'):
            from web.services.gt_replay import replay_direction
            replay_direction(stock, db_path)
        cutoff=stock.get('kline_end_time')
        if not cutoff or len(cutoff)<=10 or datetime.fromisoformat(cutoff).tzinfo is not None:
            raise ValueError('请先确认样本的交易所当地历史截止时间')
        if _legacy_local_hourly(stock) is not None:
            return True,None
        if stock['market']!='cn':
            raise ValueError('缺少已确认收盘时间标签的1小时历史行情，请先补齐数据')
        if datetime.fromisoformat(cutoff).strftime('%H:%M:%S') not in ('10:30:00','11:30:00','14:00:00','15:00:00'):
            raise ValueError('样本截止时点不是完整小时K线的收盘时间，请先核对历史时点')
        return True,None
    except (ValueError,TypeError,KeyError,OSError) as error:
        return False,str(error)


def _legacy_local_hourly(stock):
    """Recover a legacy program window locally, without inventing bar-end labels.

    This does not certify equality to the lost original prices. The captured
    cache and its current digest become the saved input for subsequent reruns.
    """
    card=json.loads(stock.get('score_card_json') or '{}')
    if card.get('input_evidence') or not card.get('data_start') or not card.get('total_klines'):
        return None
    from core.data.fetcher import _cache_path,load_from_csv
    import pandas as pd
    import numpy as np
    path=_cache_path(stock['symbol'])
    if not path.is_file():
        return None
    frame=load_from_csv(str(path))
    start,end=pd.Timestamp(card['data_start']),pd.Timestamp(stock['kline_end_time'])
    frame=frame.loc[(frame.index>=start)&(frame.index<=end)].copy()
    if (len(frame)!=card['total_klines'] or frame.empty or frame.index[0]!=start
            or frame.index[-1]!=end or not frame.index.is_unique
            or not frame.index.is_monotonic_increasing):
        raise ValueError('本地缓存未覆盖原分析区间，请补齐历史行情')
    frame=frame[['Open','High','Low','Close','Volume']].astype(float)
    if not np.isfinite(frame.to_numpy()).all():
        raise ValueError('本地历史行情有无效数值')
    return frame,dict(kind='legacy_local_hourly_cache',path=str(path),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        bar_time_convention='provider_hourly_timestamp',original_prices_verified=False)


def prepared_evidence(stock,db_path=None):
    original=original_evidence(stock)
    with input_db(db_path) as conn:
        row=conn.execute('SELECT * FROM gt_analysis_inputs WHERE stock_id=?',(stock['id'],)).fetchone()
    if not row or row['cutoff']!=stock.get('kline_end_time') or row['original_sha256']!=original.get('sha256'):
        return None
    return json.loads(row['evidence_json'])


def _checked_hourly(frame, stock):
    import pandas as pd
    from core.data.fetcher import validate_hourly_data
    frame=validate_hourly_data(frame).copy()
    if frame.index.tz is not None:
        raise ValueError('小时行情须使用交易所当地时间')
    cutoff=pd.Timestamp(stock['kline_end_time'])
    frame=frame.loc[frame.index<=cutoff].tail(300)
    if len(frame)<90:
        raise ValueError('截至样本时点的完整小时行情不足90根，暂不能生成六维分析')
    if frame.index[-1]!=cutoff:
        raise ValueError('小时行情未精确覆盖样本截止时间，不使用更晚行情或悄悄前移时点')
    if stock['market']=='cn' and any(stamp.strftime('%H:%M:%S') not in ('10:30:00','11:30:00','14:00:00','15:00:00') for stamp in frame.index):
        raise ValueError('A股小时数据时间标签不符，不能将15分钟行情当作小时行情')
    if stock['market']=='us' and any(stamp.strftime('%H:%M:%S') not in ('10:30:00','11:30:00','12:30:00','13:30:00','14:30:00','15:30:00','16:00:00') for stamp in frame.index):
        raise ValueError('美股小时数据须为明确的常规时段收盘标签，不能混用开盘标签或15分钟行情')
    return frame


def hourly_input(stock):
    from web.services.gt_replay import frozen_frame
    card=json.loads(stock.get('score_card_json') or '{}')
    dataset=(card.get('input_evidence') or {}).get('dataset') or {}
    if dataset.get('period')=='1h':
        frame,evidence=frozen_frame(stock)
        return _checked_hourly(frame,stock), {'kind':'original_frozen_hourly','sha256':evidence['sha256']}
    legacy=_legacy_local_hourly(stock)
    if legacy is not None:
        return legacy
    if stock['market']!='cn':
        raise ValueError('缺少已确认收盘时间标签的美股1小时历史行情，请先补齐数据')
    from core.data.fetcher import _cache_path,load_from_csv,_fetch_via_sina
    cache=_cache_path(stock['symbol'])
    if cache.is_file():
        try:
            frame=_checked_hourly(load_from_csv(str(cache)),stock)
            return frame, {'kind':'local_hourly_cache','path':str(cache),'sha256':hashlib.sha256(cache.read_bytes()).hexdigest()}
        except ValueError:
            pass
    # One bounded public request, without quote/name/model analysis side effects.
    import requests
    try:
        frame=_fetch_via_sina(stock['symbol'],datalen=1500,
                              receipt_dir=config.DATA_DIR/'gt-hourly-sources'/uuid.uuid4().hex)
    except requests.RequestException as error:
        raise ValueError('暂时未能取得小时历史行情，请稍后重试') from error
    receipt=frame.attrs.get('source_receipt_directory')
    return _checked_hourly(frame,stock), {'kind':'sina_60m','receipt_directory':receipt}



def prepare(stock,db_path=None):
    from web.services.gt_replay import replay_availability
    if not stock.get('is_gt_sample') or replay_availability(stock,db_path=db_path)[0]:
        return
    allowed,reason=preparation_availability(stock, db_path)
    if not allowed:
        raise ValueError(reason)
    frame,source=hourly_input(stock)
    dataset={'schema_version':1,'symbol':stock['symbol'],'market':stock['market'],
             'period':'1h','timezone':'Asia/Shanghai' if stock['market']=='cn' else 'America/New_York',
             'bar_time_convention':source.get('bar_time_convention','exchange_local_bar_end'),'cutoff':str(frame.index[-1]),
             'bars':[{'id':i,'time':str(stamp),**{k:float(row[k]) for k in ('Open','High','Low','Close','Volume')}}
                     for i,(stamp,row) in enumerate(frame.iterrows())]}
    digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    evidence={'dataset':dataset,'sha256':digest,'historical_source':source}
    original=original_evidence(stock)
    with input_db(db_path) as conn:
        conn.execute('BEGIN IMMEDIATE')
        current=conn.execute('SELECT * FROM stocks WHERE id=?',(stock['id'],)).fetchone()
        if not current or current['score_card_json']!=stock.get('score_card_json') or current['kline_end_time']!=stock.get('kline_end_time'):
            raise ValueError('准备期间样本发生变化，请重新操作')
        conn.execute('''INSERT INTO gt_analysis_inputs(stock_id,cutoff,original_sha256,evidence_json,original_record_json,created_at)
            VALUES (?,?,?,?,?,?) ON CONFLICT(stock_id) DO UPDATE SET cutoff=excluded.cutoff,
            original_sha256=excluded.original_sha256,evidence_json=excluded.evidence_json,
            original_record_json=excluded.original_record_json,created_at=excluded.created_at''',
            (stock['id'],stock['kline_end_time'],original.get('sha256'),json.dumps(evidence,ensure_ascii=False),json.dumps(stock,ensure_ascii=False),datetime.now().isoformat()))


def verifies_revision(stock,original_sha256,current_sha256,db_path=None):
    with input_db(db_path) as conn:
        row=conn.execute('SELECT * FROM gt_analysis_inputs WHERE stock_id=?',(stock['id'],)).fetchone()
    if (row and row['cutoff']==stock.get('kline_end_time') and row['original_sha256']==original_sha256
            and json.loads(row['evidence_json']).get('sha256')==current_sha256):
        return True
    from web.services.gt_cutoff_revisions import verifies_revision as verifies_cutoff_revision
    return verifies_cutoff_revision(stock, original_sha256, current_sha256, db_path)
