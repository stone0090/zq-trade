"""Exchange sessions, holidays and breaks; refuse automatic scans if calendar is unavailable."""
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pandas as pd

CALENDARS = {'cn': 'XSHG', 'hk': 'XHKG', 'us': 'XNYS'}
ZONES={'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}


@lru_cache(maxsize=12)
def calendar(market, year):
    import exchange_calendars as xc
    return xc.get_calendar(CALENDARS[market], start=f'{year-1}-01-01', end=f'{year}-12-31')

def market_open(market, now=None):
    now = now or datetime.now(timezone.utc)
    minute = pd.Timestamp(now).floor('min')
    if minute.tzinfo is None:
        raise ValueError('市场时钟必须带时区')
    return bool(calendar(market, now.year).is_open_on_minute(minute, ignore_breaks=False))

def validate_data_time(market, value, now=None):
    """Require a bar from the current exchange session, not an old cached close."""
    now = now or datetime.now(timezone.utc)
    bar = pd.Timestamp(value)
    if bar.tzinfo is None:
        bar = bar.tz_localize(ZONES[market])
    age = (pd.Timestamp(now)-bar).total_seconds()
    if age < -300 or age > 2 * 3600:
        if age < -300:
            raise ValueError(f'行情时间 {bar.isoformat()} 超前于当前时间，暂不生成交易提醒')
        closed=not market_open(market,now)
        context='当前市场休市，' if closed else ''
        raise ValueError(f'{context}最新K线为 {bar.isoformat()}，距今 {age/3600:.1f} 小时，超过实时提醒的2小时时效限制；历史形态可按截止时间加入标注')
    cal = calendar(market, now.year)
    bar_minute=bar.floor('min')
    # Providers may label a completed bar by its closing minute (e.g. 12:00 HK or 16:00 US).
    if not (cal.is_open_on_minute(bar_minute, ignore_breaks=False) or
            cal.is_open_on_minute(bar_minute-pd.Timedelta(minutes=1), ignore_breaks=False)):
        raise ValueError('K线时间不在交易时段，暂不生成交易提醒')
    current_session = cal.minute_to_session(pd.Timestamp(now).floor('min'), direction='previous')
    bar_session = cal.minute_to_session(bar.floor('min'), direction='previous')
    if current_session != bar_session:
        raise ValueError('K线不属于当前交易日，暂不生成交易提醒')


def validate_analysis_time(market, value, now=None, *, include_hk_auction=False):
    """Closed markets use the last trading minute as their freshness reference.

    Real-time delivery still uses validate_data_time against wall-clock time.
    """
    now = now or datetime.now(timezone.utc)
    if market_open(market, now):
        validate_data_time(market, value, now)
        return 'live'
    cal = calendar(market, now.year)
    current = pd.Timestamp(now)
    bar = pd.Timestamp(value)
    if bar.tzinfo is None:
        bar = bar.tz_localize(cal.tz)
    if include_hk_auction and market=='hk':
        local=bar.tz_convert(cal.tz);session=local.date().isoformat()
        if cal.is_session(session):
            close=cal.session_close(session)
            if close<bar<=close+pd.Timedelta(minutes=10):
                if bar>current:raise ValueError('港股收市竞价尚未完成')
                bar=close # Explicit research auction evidence; live alert validation stays unchanged.
    if (bar-current).total_seconds() > 300:
        raise ValueError('行情时间超前于当前时间，无法分析')
    minute = bar.floor('min')
    if not (cal.is_open_on_minute(minute, ignore_breaks=False) or
            cal.is_open_on_minute(minute-pd.Timedelta(minutes=1), ignore_breaks=False)):
        raise ValueError('K线时间不在交易时段，无法分析')
    index = cal.minutes.searchsorted(current.floor('min'), side='right')-1
    if index < 0:
        raise ValueError('缺少最近交易时段的日历，无法分析')
    reference = cal.minutes[index]
    if cal.minute_to_session(minute, direction='previous') != cal.minute_to_session(reference):
        raise ValueError('行情未更新到最近一个交易日，请刷新行情后重试')
    if (reference-bar).total_seconds() > 7200:
        raise ValueError('行情缺少最近交易时段的K线，请刷新行情后重试')
    return 'closed'


def session_slots(market,day):
    """Completed hourly buckets, including the last shorter bucket of a session.

    One minute is an operational feed allowance, not a trading-method rule.
    HK Yahoo buckets are anchored to 09:30 across the lunch break.
    """
    cal=calendar(market,day.year)
    if not cal.is_session(str(day)):return []
    start=cal.session_open(str(day)).to_pydatetime();end=cal.session_close(str(day)).to_pydatetime()
    a=cal.session_break_start(str(day));b=cal.session_break_end(str(day))
    segments=[(start,a.to_pydatetime()),(b.to_pydatetime(),end)] if not pd.isna(a) else [(start,end)]
    slots=[]
    for opening,closing in segments:
        tick=(start+timedelta(hours=1)) if market=='hk' else opening+timedelta(hours=1)
        while tick<=opening:tick+=timedelta(hours=1)
        while tick<closing:
            slots.append(tick+timedelta(minutes=1));tick+=timedelta(hours=1)
        # At close/break the last bar is collected at the next open minute.
        slots.append(closing+timedelta(minutes=1))
    return sorted(set(slots))


def latest_bucket(market,now):
    day=now.astimezone(ZoneInfo(ZONES[market])).date()
    # Includes full close and half-day buckets, even while the market is shut.
    for offset in range(40):
        slots=[s-timedelta(minutes=1) for s in session_slots(market,day-timedelta(days=offset)) if s-timedelta(minutes=1)<=now]
        if slots:return max(slots)
    raise ValueError('缺少最近完整小时边界')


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
