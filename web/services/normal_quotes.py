"""Reuse qualified completed-bar receipts until another bucket has completed.

Research's fresh-HTTP contract is unchanged. Failed refreshes never fall back
to an older bucket, and old unqualified CSV files are not treated as live input.
"""
import hashlib,json,logging
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import pandas as pd
from web import config
from web.services.opportunity_horizon import session_slots,ZONES
from web.services.market_clock import validate_analysis_time
from web.services.research_quotes import fetch_research_bars

logger=logging.getLogger(__name__)

def latest_bucket(market,now):
    day=now.astimezone(ZoneInfo(ZONES[market])).date()
    # Includes full close and half-day buckets, even while the market is shut.
    for offset in range(40):
        slots=[s-timedelta(minutes=1) for s in session_slots(market,day-timedelta(days=offset)) if s-timedelta(minutes=1)<=now]
        if slots:return max(slots)
    raise ValueError('缺少最近完整小时边界')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def analysis_mode(market,value,now=None):
    """Analyze the latest completed session even before today's first full bar.

    This does not qualify a real-time alert; delivery still checks wall-clock
    freshness and the actual current session independently.
    """
    now=now or datetime.now(timezone.utc)
    try:return validate_analysis_time(market,value,now,include_hk_auction=market=='hk')
    except ValueError:
        reference=latest_bucket(market,now)
        validate_analysis_time(market,value,reference,include_hk_auction=market=='hk')
        return 'closed'

def fetch_bars(symbol,market,*,receipt_dir=None,now=None):
    now=now or datetime.now(timezone.utc)
    path=config.DB_PATH.parent/'normal_quote_cache'/(market+'_'+hashlib.sha256(symbol.encode()).hexdigest()+'.json')
    try:
        saved=json.loads(path.read_text());payload=saved['payload']
        if saved['sha256']!=digest(payload) or (payload['symbol'],payload['market'])!=(symbol,market):raise ValueError('缓存校验不一致')
        meta=payload['metadata'];end=pd.Timestamp(meta['closed_bar_end'])
        reference=pd.Timestamp(latest_bucket(market,now))
        mode=analysis_mode(market,end,now)
        if end>pd.Timestamp(now) or (end<reference and not(mode=='closed' and pd.Timestamp(meta.get('fetched_at','1900-01-01T00:00:00+00:00'))>=reference)):
            raise ValueError('缓存未覆盖最新完整小时')
        # Receipt existence is part of cache qualification, not a new HTTP claim.
        receipt=meta['source_receipt'];directory=__import__('pathlib').Path(receipt['directory'])
        if json.loads((directory/'receipt.json').read_text())!=receipt:raise ValueError('来源回执不一致')
        if hashlib.sha256((directory/'response.body').read_bytes()).hexdigest()!=receipt['response_sha256']:raise ValueError('来源原件校验失败')
        raw=payload['frame']
        frame=pd.DataFrame(raw['data'],columns=raw['columns'],index=pd.DatetimeIndex(raw['index']))
        frame.index.name=raw['index_name'];frame.attrs=payload['attrs']
        return frame,{**meta,'mode':mode,'cache_used':True,'cache_reused_at':now.isoformat(),'cache_sha256':saved['sha256']}
    except (OSError,ValueError,KeyError,TypeError):pass
    frame,meta=fetch_research_bars(symbol,market,receipt_dir=receipt_dir,analysis_only=True)
    if meta.get('source_receipt'):
        payload={'symbol':symbol,'market':market,'metadata':meta,'attrs':frame.attrs,
                 'frame':{'columns':list(frame.columns),'index':[t.isoformat() for t in frame.index],
                          'index_name':frame.index.name,'data':[[float(v) for v in row] for row in frame.itertuples(index=False,name=None)]}}
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            temporary=path.with_suffix('.tmp')
            temporary.write_text(json.dumps({'payload':payload,'sha256':digest(payload)},ensure_ascii=False,allow_nan=False))
            temporary.replace(path)
        except (OSError,TypeError,ValueError):logger.warning('已取得真实行情，但本地缓存未保存：%s',symbol)
    return frame,meta
