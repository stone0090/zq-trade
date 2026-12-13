"""Count independent adverse body excursions from a repeatedly reacquired price layer."""
from math import ceil, sqrt
from statistics import median


def excursions(market, p, native, shared):
    spans=shared['market_lk_input']['spans']
    broad=spans['balance_envelope_96']
    own=(native or {}).get('span')
    if own and own[1]-own[0]+1>=90:
        return dict(status='complete_native_contour')
    if not broad or broad[1]-broad[0]+1<90 or broad[1]>=p['bar']:
        return dict(status='no_established_broad_envelope')
    start,stop=broad
    bars=market['bars'][start:stop+1]
    sign=1 if p['direction']=='long' else -1
    unit=median(b['High']-b['Low'] for b in bars)
    if unit<=0:
        return dict(status='no_price_unit')
    width=ceil(sqrt(len(bars)))
    center=median(sign*b['Close'] for b in bars[-width:])
    lower=center-unit
    upper=center+unit
    events=[]
    break_at=None
    for i,b in enumerate(bars,start):
        opened,closed=sign*b['Open'],sign*b['Close']
        # The open is a known traded print before this bar's close. It can
        # complete an earlier trip and start a new body departure on this bar.
        if break_at is not None and lower<=opened<=upper:
            events.append(dict(departed=break_at,revisited=i,via='open'))
            break_at=None
        if break_at is not None and lower<=closed<=upper:
            events.append(dict(departed=break_at,revisited=i,via='close'))
            break_at=None
        if break_at is None and lower<=opened<=upper and opened-closed>=2*unit and closed<lower:
            break_at=i
    result=dict(status='measured',scope=broad,terminal_width=width,price_level=sign*center,
                candle_range=unit,events=events,unclosed_departure=break_at)
    return {**result,'proposal':'C' if len(events)>=3 and break_at is None else None}
