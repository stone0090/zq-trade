"""Local HTTP snapshot evidence. Observation time is not historical availability."""
import hashlib,json,uuid
from pathlib import Path
from datetime import datetime,timezone
from .scan_joint_m29.contract import sha

VERSION='research-quotes-m32-v1'

def rows(frame):
    return [{'source_time':str(t),**{k:float(r[k]) for k in ('Open','High','Low','Close','Volume')}} for t,r in frame.iterrows()]

def write(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)

def capture(response,directory,url,*,parameters=None):
    if directory is None:return None
    raw=response.content
    if not isinstance(raw,bytes):return None
    directory=Path(directory)/uuid.uuid4().hex;directory.mkdir(parents=True)
    (directory/'response.body').write_bytes(raw)
    record={'requested_url':url,'status_code':response.status_code,'response_sha256':hashlib.sha256(raw).hexdigest(),
            'requested_parameters':parameters if parameters is not None else {'range':'3mo','interval':'1h','includePrePost':'false'},
            'response_observed_at':datetime.now(timezone.utc).isoformat(),
            'headers':{k:response.headers.get(k) for k in ('Date','Content-Type')},
            'availability_meaning':'this complete snapshot observed by this time; per-bar first publication unknown'}
    write(directory/'http.json',record)
    return directory

def finish(directory,frame,complete,*,market,symbol,label,evaluation_cutoff):
    if directory is None:return None
    directory=Path(directory);http=json.loads((directory/'http.json').read_text())
    raw_rows=rows(frame);closed_rows=rows(complete)
    close_times=complete.attrs['closed_bar_times'];spans=complete.attrs.get('bar_spans',[])
    for i,row in enumerate(closed_rows):
        row['bar_close']=close_times[i]
        if len(spans)==len(closed_rows):row['span']=spans[i]
    write(directory/'normalized.json',raw_rows);write(directory/'completed.json',closed_rows)
    receipt={'version':VERSION,'directory':str(directory),'market':market,'symbol':symbol,'provider_time_label':label,
        'response_sha256':http['response_sha256'],'normalized_sha256':sha(raw_rows),'completed_sha256':sha(closed_rows),
        'evaluation_cutoff':evaluation_cutoff.isoformat(),'snapshot_observed_at':http['response_observed_at'],
        'provider_observed_through':frame.attrs.get('provider_observed_through'),
        'frame_attrs':{k:frame.attrs[k] for k in ('provider','provider_session_ends','provider_observed_through') if k in frame.attrs},
        'rows':len(closed_rows),'historical_first_available_at':'unknown','qualification':'live_snapshot_only'}
    write(directory/'receipt.json',receipt)
    return receipt

def verify(receipt,public):
    """Replay raw normalization/completion; qualify only this captured live snapshot."""
    checks={'source':'unknown','cutoff':'unknown','closed_bars':'unknown'}
    proof={'scope':'current HTTP snapshot; no historical available_at inferred','historical_available_at':'unknown'}
    if not isinstance(receipt,dict) or receipt.get('version')!=VERSION:return checks,proof
    if receipt.get('market')=='cn':return _verify_sina(receipt,public)
    try:
        import pandas as pd
        from urllib.parse import urlparse
        from core.data.fetcher import _parse_yahoo_chart,validate_hourly_data
        from .research_quotes import completed_bars
        directory=Path(receipt['directory']);saved=json.loads((directory/'receipt.json').read_text())
        if public.get('input_sha256')!=sha({k:v for k,v in public.items() if k!='input_sha256'}):raise ValueError('public_input_sha_mismatch')
        if saved!=receipt:raise ValueError('receipt_binding_mismatch')
        if not public['source'].endswith(':receipt:'+sha(receipt)):raise ValueError('public_receipt_binding_mismatch')
        http=json.loads((directory/'http.json').read_text());raw=(directory/'response.body').read_bytes()
        normalized=json.loads((directory/'normalized.json').read_text());closed=json.loads((directory/'completed.json').read_text())
        if hashlib.sha256(raw).hexdigest()!=receipt['response_sha256'] or http['response_sha256']!=receipt['response_sha256']:raise ValueError('raw_sha_mismatch')
        if sha(normalized)!=receipt['normalized_sha256'] or sha(closed)!=receipt['completed_sha256']:raise ValueError('normalized_sha_mismatch')
        endpoint=urlparse(http['requested_url'])
        if endpoint.scheme!='https' or endpoint.hostname not in ('query1.finance.yahoo.com','query2.finance.yahoo.com') or http['status_code']!=200:raise ValueError('unsupported_http_source')
        if receipt['market'] not in ('us','hk') or receipt['provider_time_label']!='start':raise ValueError('unsupported_time_semantics')
        ticker=receipt['symbol'] if receipt['market']=='us' else str(int(receipt['symbol'])).zfill(4)+'.HK'
        if endpoint.path!='/v8/finance/chart/'+ticker:raise ValueError('source_symbol_mismatch')
        payload=json.loads(raw)
        if http.get('requested_parameters')!={'range':'3mo','interval':'1h','includePrePost':'false'}:raise ValueError('request_interval_mismatch')
        zone={'us':'America/New_York','hk':'Asia/Hong_Kong'}[receipt['market']]
        if public.get('market')!=receipt['market'] or public.get('timezone')!=zone:raise ValueError('public_market_timezone_mismatch')
        if payload['chart']['result'][0]['meta'].get('exchangeTimezoneName')!=zone:raise ValueError('source_timezone_missing_or_mismatch')
        frame=validate_hourly_data(_parse_yahoo_chart(payload,ticker))
        if rows(frame)!=normalized:raise ValueError('raw_normalization_mismatch')
        frame.attrs.update(receipt['frame_attrs'])
        market_meta=payload['chart']['result'][0]['meta']
        if market_meta.get('symbol')!=ticker or market_meta.get('dataGranularity')!='1h':raise ValueError('provider_symbol_or_interval_mismatch')
        if type(market_meta.get('regularMarketTime')) is not int or market_meta['regularMarketTime']<=0:raise ValueError('invalid_provider_observed_time')
        observed=datetime.fromtimestamp(market_meta['regularMarketTime'],timezone.utc)
        if datetime.fromisoformat(frame.attrs['provider_observed_through'])!=observed:raise ValueError('provider_observation_mismatch')
        if receipt['market']=='hk':
            periods=market_meta['tradingPeriods']
            actual={datetime.fromtimestamp(p['start'],__import__('zoneinfo').ZoneInfo(zone)).date().isoformat():datetime.fromtimestamp(p['end'],timezone.utc).isoformat() for day in periods for p in day}
            if frame.attrs.get('provider_session_ends')!=actual or frame.attrs.get('provider')!='yahoo':raise ValueError('provider_session_mismatch')
        cutoff=datetime.fromisoformat(public['decision_cutoff']);evaluation=datetime.fromisoformat(receipt['evaluation_cutoff']);seen=datetime.fromisoformat(http['response_observed_at'])
        if any(v.tzinfo is None for v in (cutoff,evaluation,seen,observed)):raise ValueError('unqualified_offset')
        if seen!=datetime.fromisoformat(receipt['snapshot_observed_at']) or seen>cutoff or evaluation!=cutoff or observed>cutoff:raise ValueError('snapshot_available_after_cutoff')
        complete=completed_bars(frame,receipt['market'],'start',evaluation)
        rebuilt=rows(complete);spans=complete.attrs.get('bar_spans',[])
        for i,row in enumerate(rebuilt):
            row['bar_close']=complete.attrs['closed_bar_times'][i]
            if len(spans)==len(rebuilt):row['span']=spans[i]
        if rebuilt!=closed:raise ValueError('completion_replay_mismatch')
        by_close={datetime.fromisoformat(r['bar_close']):r for r in closed}
        for bar in public['bars']:
            close=datetime.fromisoformat(bar['source_time']);row=by_close.get(close)
            if row is None or close>cutoff or close>observed:raise ValueError('unclosed_or_missing_row')
            if any(bar[k.lower()]!=row[k] for k in ('Open','High','Low','Close','Volume')):raise ValueError('public_row_mismatch')
            if datetime.fromisoformat(bar['bar_close'])!=close:raise ValueError('public_close_mismatch')
            if bar.get('available_at') is not None:
                if datetime.fromisoformat(bar['available_at'])>cutoff:raise ValueError('future_available_at')
                raise ValueError('historical_availability_not_proven')
        checks={k:'met' for k in checks}
        proof.update(verified_rows=len(public['bars']),receipt_directory=str(directory),response_sha256=receipt['response_sha256'],
                     normalized_sha256=receipt['normalized_sha256'],completed_sha256=receipt['completed_sha256'],
                     snapshot_available_by=seen.isoformat(),evaluation_cutoff=cutoff.isoformat(),conversion_version=VERSION)
    except (ValueError,TypeError,KeyError,OSError,IndexError) as ex:
        proof['issue']=str(ex) if isinstance(ex,ValueError) else type(ex).__name__
    return checks,proof


def _verify_sina(receipt,public):
    """Replay this snapshot under explicit 60m end-label adapter semantics.

    The body does not echo the symbol or provider observation watermark. Symbol
    binding comes from the captured request; per-bar first availability remains
    unknown. Calendar/end labels qualify completed buckets, not trade quality.
    """
    checks={'source':'unknown','cutoff':'unknown','closed_bars':'unknown'}
    proof={'scope':'captured Sina HTTP snapshot and explicit end-label adapter replay',
           'symbol_binding':'captured request URL; body does not echo symbol',
           'historical_available_at':'unknown','provider_observed_through':'unknown',
           'completion_basis':'60m end labels, exchange calendar, current snapshot cutoff'}
    try:
        from urllib.parse import urlparse,parse_qs
        from zoneinfo import ZoneInfo
        from core.data.fetcher import _parse_sina_chart,validate_hourly_data
        from .research_quotes import completed_bars
        from .market_clock import calendar
        import pandas as pd
        directory=Path(receipt['directory']);saved=json.loads((directory/'receipt.json').read_text())
        http=json.loads((directory/'http.json').read_text());raw=(directory/'response.body').read_bytes()
        normalized=json.loads((directory/'normalized.json').read_text());closed=json.loads((directory/'completed.json').read_text())
        if saved!=receipt or public.get('input_sha256')!=sha({k:v for k,v in public.items() if k!='input_sha256'}):raise ValueError('receipt_or_public_binding_mismatch')
        if not public['source'].endswith(':receipt:'+sha(receipt)):raise ValueError('public_receipt_binding_mismatch')
        if hashlib.sha256(raw).hexdigest()!=receipt['response_sha256'] or http['response_sha256']!=receipt['response_sha256']:raise ValueError('raw_sha_mismatch')
        if sha(normalized)!=receipt['normalized_sha256'] or sha(closed)!=receipt['completed_sha256']:raise ValueError('normalized_sha_mismatch')
        endpoint=urlparse(http['requested_url']);symbol=receipt['symbol']
        if len(symbol)!=6 or not symbol.isdigit():raise ValueError('invalid_cn_symbol')
        expected={'symbol':('sh' if symbol.startswith('6') else 'sz')+symbol,'scale':'60','ma':'no','datalen':'1500'}
        if endpoint.scheme!='https' or endpoint.hostname!='quotes.sina.cn' or endpoint.path!='/cn/api/jsonp_v2.php/var/CN_MarketDataService.getKLineData' or http['status_code']!=200:raise ValueError('unsupported_http_source')
        if parse_qs(endpoint.query)!={k:[v] for k,v in expected.items()} or http.get('requested_parameters')!=expected:raise ValueError('source_symbol_or_interval_mismatch')
        if receipt['provider_time_label']!='end' or public.get('bar_time_convention')!='completed_bar_end_exchange_local' or public.get('market')!='cn' or public.get('timezone')!='Asia/Shanghai':raise ValueError('unsupported_time_semantics')
        if receipt.get('provider_observed_through') is not None or receipt.get('frame_attrs'):raise ValueError('unsupported_provider_watermark')
        frame=validate_hourly_data(_parse_sina_chart(raw.decode('gbk')))
        if rows(frame)!=normalized:raise ValueError('raw_normalization_mismatch')
        cutoff=datetime.fromisoformat(public['decision_cutoff']);evaluation=datetime.fromisoformat(receipt['evaluation_cutoff']);seen=datetime.fromisoformat(http['response_observed_at'])
        if any(t.tzinfo is None for t in (cutoff,evaluation,seen)):raise ValueError('unqualified_offset')
        if evaluation!=cutoff or seen!=datetime.fromisoformat(receipt['snapshot_observed_at']) or seen>cutoff:raise ValueError('snapshot_available_after_cutoff')
        # A start-labelled or off-session row cannot pass by merely being old.
        for value in frame.index:
            t=pd.Timestamp(value).tz_localize(ZoneInfo('Asia/Shanghai'));cal=calendar('cn',t.year);session=t.date().isoformat()
            if not cal.is_session(session):raise ValueError('non_session_cn_row')
            anchors=(cal.session_open(session),cal.session_break_end(session))
            if not any(t==a+pd.Timedelta(hours=h) for a in anchors for h in (1,2)):raise ValueError('invalid_cn_hour_end')
        complete=completed_bars(frame,'cn','end',evaluation);rebuilt=rows(complete)
        for i,row in enumerate(rebuilt):row['bar_close']=complete.attrs['closed_bar_times'][i]
        if rebuilt!=closed:raise ValueError('completion_replay_mismatch')
        by_close={datetime.fromisoformat(r['bar_close']):r for r in closed}
        for bar in public['bars']:
            t=datetime.fromisoformat(bar['source_time']);row=by_close.get(t)
            if row is None or t>cutoff or t>seen:raise ValueError('unclosed_or_missing_row')
            if datetime.fromisoformat(bar['bar_close'])!=t or any(bar[k.lower()]!=row[k] for k in ('Open','High','Low','Close','Volume')):raise ValueError('public_row_mismatch')
            if bar.get('available_at') is not None:raise ValueError('historical_availability_not_proven')
        checks={k:'met' for k in checks}
        proof.update(verified_rows=len(public['bars']),receipt_directory=str(directory),response_sha256=receipt['response_sha256'],snapshot_available_by=seen.isoformat(),evaluation_cutoff=cutoff.isoformat(),conversion_version=VERSION)
    except (ValueError,TypeError,KeyError,OSError,IndexError) as ex:
        proof['issue']=str(ex) if isinstance(ex,ValueError) else type(ex).__name__
    return checks,proof
