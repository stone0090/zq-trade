"""Find the first completed review session after an earlier balance is spent."""
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo


def clock(value, zone):
    parsed = datetime.fromisoformat(value)
    return parsed.astimezone(zone).replace(tzinfo=None) if parsed.tzinfo else parsed


def regular_close(times):
    observed = {}
    for bar in times:
        observed[bar.date()] = max(bar.time(), observed.get(bar.date(),bar.time()))
    maxima = Counter(observed.values())
    if not maxima:
        return None
    regular, count = max(maxima.items(),key=lambda item:(item[1],item[0]))
    return regular if count >= 3 and count*2 > len(observed) else None


def choose(market, main, band, structure):
    at, side, grades=(main[k] for k in ('bar','direction','grades'))
    if not band or not structure or grades['dl']!='S' or grades['sf']!='2nd':
        return None
    if any(grades[d] not in ('S','A','B') for d in ('pt','lk')):
        return None
    start, end = structure
    if at-start<90 or end<at-1:
        return None
    sign=1 if side=='long' else -1
    high,low=('High','Low') if sign==1 else ('Low','High')
    bars=market['bars']
    inner,outer=sorted(sign*r for r in band)
    so,sc=(sign*bars[at][k] for k in ('Open','Close'))
    if not so<=inner<outer<sc:
        return None
    forming=bars[start:at]
    width=max(sign*r[high] for r in forming)-min(sign*r[low] for r in forming)
    if width<=outer-inner:
        return None
    zone=ZoneInfo(market['timezone'])
    past=[clock(r['time'],zone) for r in forming]
    # Discard an incomplete final session when inferring the normal close.
    limit=regular_close([r for r in past if r.date()!=clock(bars[at]['time'],zone).date()])
    if limit is None:
        return None
    spent=None
    for j in range(at+1,len(bars)):
        bar=bars[j]
        ending=sign*bar['Close']
        if ending<=outer:
            return None
        if spent is None and ending>outer+width and sign*bar['Open']<=outer+width:
            spent=j
        if spent is None or j==spent:
            continue
        # Only a fully completed session can confirm retreat after the
        # large release. Do not substitute the last available candle.
        when=clock(bar['time'],zone)
        if when.time()==limit and sign*bar[high]<sign*bars[spent]['Open']:
            return dict(bar=j, old_span=[start,at-1], anchor=at, extended_at=spent,
                        prior_width=width, band=band, normal_close=limit.isoformat(),
                        mode='spent_old_structure')
    return None
