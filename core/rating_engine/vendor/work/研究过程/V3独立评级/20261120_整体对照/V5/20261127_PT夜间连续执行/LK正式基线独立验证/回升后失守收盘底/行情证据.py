"""Check whether a recovered inner floor actually failed before launch."""
from statistics import median


def evidence(bars, side, obs):
    if not obs or obs['local_status']!='measured':
        return dict(status='missing_measured_pullback')
    start,end=obs['span']
    peak,low=obs['peak'],obs['low']
    if not start<=peak<low<end-3<len(bars):
        return dict(status='no_closed_rebound_window')
    sign=1 if side=='long' else -1

    def normalized(bar):
        return (sign*bar['Open'],sign*bar['Close'],
                sign*bar['High' if sign==1 else 'Low'],
                sign*bar['Low' if sign==1 else 'High'])

    rows=[normalized(b) for b in bars[start:end+1]]
    typical=median(h-l for _,_,h,l in rows)
    if typical<=0:
        return dict(status='missing_price_unit')
    epsilon=typical*1e-8
    floor=rows[low-start]
    later=rows[low-start+1:]
    last=rows[-1]
    trial=next((i for i,row in enumerate(later[:-3],low+1) if min(row[:2])>max(floor[:2])+epsilon),None)
    closes=[k[1] for k in rows[-3:]]
    last_reached_wick=last[1]<=floor[3]+epsilon
    stayed_below_floor=all(c<floor[1]-epsilon for c in closes)
    three_lower=all(a>b+epsilon for a,b in zip(closes,closes[1:]))
    closes_at_adverse_wick=abs(last[1]-last[3])<=epsilon
    proved=all((trial is not None, last_reached_wick, stayed_below_floor, three_lower, closes_at_adverse_wick))
    return dict(status='measured', peak=peak, low=low, rebound=trial, finish=end,
                original_close=sign*floor[1], original_wick=sign*floor[3],
                closes=[sign*c for c in closes], last_reached_wick=last_reached_wick,
                stayed_below_floor=stayed_below_floor, three_lower=three_lower,
                closes_at_adverse_wick=closes_at_adverse_wick, proposal='C' if proved else None)
