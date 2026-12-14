"""Explicit research feed adapters; provider labels and closure are not guessed."""
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import os
from web.services.market_clock import calendar,validate_analysis_time

STALE_SESSION = '行情未更新到最近一个交易日，请刷新行情后重试'
STALE_HOUR_PREFIX = STALE_SESSION + '；[stale-hour-v1] 来源='

def completed_bars(frame,market,label,now=None):
    now=now or datetime.now(timezone.utc)
    if label not in ('start','end'):raise ValueError('须显式声明供应商K线时间为开始或结束')
    frame=frame.copy();zone=ZoneInfo({'us':'America/New_York','hk':'Asia/Hong_Kong','cn':'Asia/Shanghai'}[market]);ends=[];keep=[]
    cal=calendar(market,now.year);spans=[];
    observed=frame.attrs.get('provider_observed_through')
    # Session/lunch closure cannot prove a delayed provider observed bucket end.
    # Historical analysis remains usable through earlier confirmed buckets.
    coverage_limit=pd.Timestamp(now)
    if observed is not None:
        coverage_limit=min(coverage_limit,pd.Timestamp(observed))
    yahoo_hk=market=='hk' and frame.attrs.get('provider')=='yahoo'
    for i,value in enumerate(frame.index):
        t=pd.Timestamp(value)
        if t.tzinfo is None:t=t.tz_localize(zone)
        if label=='end':end=t
        else:
            minute=t.floor('min')
            if yahoo_hk:
                # The real 12:30 Yahoo bucket covers 13:00-13:30, not lunch trades.
                session=t.tz_convert(zone).date().isoformat()
                if not cal.is_session(session):continue
                opening=cal.session_open(session);closing=cal.session_close(session)
                if (t-opening).total_seconds()<0 or (t-opening).total_seconds()%3600:continue
                provider_end=frame.attrs.get('provider_session_ends',{}).get(session)
                if not provider_end:raise ValueError('港股供应商缺少该交易日收市边界')
                actual_end=pd.Timestamp(provider_end)
                if actual_end<closing or actual_end>closing+pd.Timedelta(minutes=10):raise ValueError('港股供应商收市边界无法核验')
                brk_start=cal.session_break_start(session);brk_end=cal.session_break_end(session)
                segments=[(opening,brk_start),(brk_end,actual_end)] if not pd.isna(brk_start) else [(opening,actual_end)]
                covered=[(max(t,a),min(t+pd.Timedelta(hours=1),b)) for a,b in segments if max(t,a)<min(t+pd.Timedelta(hours=1),b)]
                if not covered:continue
                end=covered[-1][1]
                if end>coverage_limit:continue
                keep.append(i);ends.append(end);spans.append({'provider_start':t.tz_convert(zone).isoformat(),'coverage':[[a.tz_convert(zone).isoformat(),b.tz_convert(zone).isoformat()] for a,b in covered]});continue
            if not cal.is_open_on_minute(minute,ignore_breaks=False):continue
            # Generic start labels still require actual session anchors.
            session=cal.minute_to_session(minute);opening=cal.session_open(session)
            anchors=[opening]
            try:
                brk=cal.session_break_end(session)
                if not pd.isna(brk):anchors.append(brk)
            except (AttributeError,ValueError):pass
            if not any((t-a).total_seconds()>=0 and (t-a).total_seconds()%3600==0 for a in anchors):continue
            end=min(t+pd.Timedelta(hours=1),cal.session_close(session))
            try:
                start=cal.session_break_start(session)
                if not pd.isna(start) and t<start:end=min(end,start)
            except (AttributeError,ValueError):pass
        if end>coverage_limit:continue
        keep.append(i);ends.append(end)
    if not keep:raise ValueError('尚无可核验的完整小时K线')
    out=frame.iloc[keep].copy();out.attrs.update(provider_time_label=label,closed_bar_times=[x.isoformat() for x in ends],quote_bar_end=ends[-1].isoformat(),bar_spans=spans)
    return out

def _fetch_yahoo_response(ticker,receipt_dir=None):
    """Bounded same-provider endpoint failover; never a cache fallback."""
    import requests
    from urllib.request import getproxies
    proxy=os.environ.get('ZQ_RESEARCH_QUOTE_PROXY')
    if not proxy:
        configured=getproxies()
        proxy=configured.get('https') or configured.get('http')
    attempts=[]
    for host in ('query1','query2'):
        try:
            response=requests.get('https://'+host+'.finance.yahoo.com/v8/finance/chart/'+ticker,
                params={'range':'3mo','interval':'1h','includePrePost':'false'},
                headers={'User-Agent':'Mozilla/5.0'},timeout=(8,15),
                proxies=({'http':proxy,'https':proxy} if proxy else None))
            from web.services.source_receipts import capture
            receipt=capture(response,receipt_dir,'https://'+host+'.finance.yahoo.com/v8/finance/chart/'+ticker)
            response._zq_source_receipt=receipt
            response.raise_for_status()
            return response,host,attempts
        except requests.RequestException as exc:
            attempts.append({'host':host,'error_type':type(exc).__name__})
            if receipt_dir is not None:
                from pathlib import Path
                import uuid
                from web.services.source_receipts import write
                directory=Path(receipt_dir)/('failure_'+uuid.uuid4().hex);directory.mkdir(parents=True)
                write(directory/'failure.json',{'host':host,'error_type':type(exc).__name__,
                    'failed_at':datetime.now(timezone.utc).isoformat(),'cache_used':False})
    raise ValueError('Yahoo两个行情端点均失败：'+str(attempts))

def fetch_research_bars(symbol,market,now=None,*,receipt_dir=None,analysis_only=False):
    """Fresh HTTP response only, no local cache fallback or external notifications."""
    explicit_now=now is not None
    now=now or datetime.now(timezone.utc)
    receipt=None
    from core.data.fetcher import _parse_yahoo_chart,_fetch_via_sina,validate_hourly_data
    if market=='cn':
        frame=_fetch_via_sina(symbol,1500,receipt_dir=receipt_dir)
        receipt=frame.attrs.pop('source_receipt_directory',None)
        if not explicit_now:now=datetime.now(timezone.utc)
        source='Sina 60m end-labeled';label='end'
    elif market in ('us','hk'):
        import requests
        ticker=symbol if market=='us' else str(int(symbol)).zfill(4)+'.HK'
        r,endpoint,request_failures=_fetch_yahoo_response(ticker,receipt_dir=receipt_dir);payload=r.json();frame=_parse_yahoo_chart(payload,ticker)
        from pathlib import Path
        candidate=getattr(r,'_zq_source_receipt',None)
        receipt=candidate if isinstance(candidate,(str,Path)) else None
        if not explicit_now:now=datetime.now(timezone.utc)
        expected_zone={'us':'America/New_York','hk':'Asia/Hong_Kong'}[market]
        if payload['chart']['result'][0]['meta'].get('exchangeTimezoneName')!=expected_zone:raise ValueError('供应商缺少明确的市场时区')
        provider_time=payload['chart']['result'][0]['meta'].get('regularMarketTime')
        if isinstance(provider_time,bool) or not isinstance(provider_time,(int,float)) or provider_time<=0:
            raise ValueError('供应商缺少最新成交时间，无法核验小时K线收完')
        observed=datetime.fromtimestamp(provider_time,timezone.utc)
        if observed>now+timedelta(minutes=5):raise ValueError('供应商成交时间超前，无法核验行情')
        frame.attrs['provider_observed_through']=observed.isoformat()
        if market=='hk':
            periods=payload['chart']['result'][0]['meta'].get('tradingPeriods',[])
            if not isinstance(periods,list):raise ValueError('港股供应商缺少可核验的会话边界')
            session_ends={datetime.fromtimestamp(p['start'],ZoneInfo('Asia/Hong_Kong')).date().isoformat():datetime.fromtimestamp(p['end'],timezone.utc).isoformat() for day in periods for p in day}
            frame.attrs.update(provider='yahoo',provider_session_ends=session_ends)
        source='Yahoo v8 60m start-labeled';label='start'
    else:raise ValueError('研究报价仅支持US/HK/CN显式来源')
    frame=validate_hourly_data(frame);complete=completed_bars(frame,market,label,now)
    if analysis_only:
        from core.data.market_clock import ZONES,analysis_mode,latest_bucket
        end=complete.attrs['quote_bar_end']
        try:
            mode=analysis_mode(market,end,now)
        except ValueError as exc:
            if str(exc)!=STALE_SESSION:raise
            try:
                reference=latest_bucket(market,now).astimezone(ZoneInfo(ZONES[market]))
            except Exception:
                # Missing diagnostic evidence must not replace the original rejection.
                raise exc from None
            raise ValueError(f'{STALE_HOUR_PREFIX}{source}；最后完整小时={pd.Timestamp(end).tz_convert(ZONES[market]).isoformat()}；参考小时={reference.isoformat()}') from exc
    else:mode=validate_analysis_time(market,complete.attrs['quote_bar_end'],now,include_hk_auction=market=='hk')
    from web.services.source_receipts import finish
    source_receipt=finish(receipt,frame,complete,market=market,symbol=symbol,label=label,evaluation_cutoff=now)
    return complete,{'source_receipt':source_receipt,'source':source,'provider_endpoint':endpoint if market in ('hk','us') else None,'request_failures':request_failures if market in ('hk','us') else [],'fetched_at':now.isoformat(),'mode':mode,'cache_used':False,'raw_last_time':str(frame.index[-1]),'closed_bar_end':complete.attrs['quote_bar_end'],'price':float(complete.iloc[-1].Close),'excluded_rows':len(frame)-len(complete),'forming_rows_excluded':len(frame)-len(complete),'exclusion_count_semantics':'forming_or_non_session_bucket','provider_time_label':label,'includes_closing_auction':market=='hk','period':'1h','bar_closed':True,'provider_observed_through':frame.attrs.get('provider_observed_through'),'completion_policy':('wall_clock_and_provider_observed_time' if frame.attrs.get('provider_observed_through') else 'wall_clock_and_provider_end_label')}
