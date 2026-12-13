"""从触价前后第一根完全离带的K线判定接触角色。"""

def visits(bars, band, end, side, mode='wick'):
    if mode not in ('wick','body') or side not in ('long','short'):
        raise ValueError('Unknown contact convention')
    want=-1 if side=='long' else 1
    lo,hi=band
    assert lo<=hi and 0<=end<len(bars)
    events=[]
    last_side=None
    start=None
    for k,b in enumerate(bars[:end+1]):
        low,high=(b['Low'],b['High']) if mode=='wick' else sorted((b['Open'],b['Close']))
        outside=-1 if high<lo else 1 if low>hi else 0
        if outside==0:
            if start is None:
                start=k
            continue
        if start is not None:
            role='unknown' if last_side is None else ('pass' if outside!=last_side else
                                                       'test' if outside==want else 'reverse')
            events.append(dict(start=start,last=k-1,confirmed=k,arrival=last_side,exit=outside,role=role))
            start=None
        last_side=outside
    if start is not None:
        events.append(dict(start=start,last=end,confirmed=None,arrival=last_side,exit=None,role='pending'))
    return events


def classify(events,q,left_end,right_start,check_role):
    if check_role:
        left=[e for e in events if e['role']=='test' and q<=e['last'] and e['confirmed']<=left_end]
        right=[e for e in events if e['role']=='test' and e['start']>=right_start]
    else:
        left=[e for e in events if q<=e['last'] and e['start']<=left_end]
        right=[e for e in events if e['start']>=right_start]
    return dict(left=[e['start'] for e in left],right=[e['start'] for e in right],keep=bool(left and right))
