def sides(lo, hi, edge):
    a,b = edge
    return 1 if lo>b else -1 if hi<a else 0


def external_trip(bars, query, end, band_kind='body', band=None):
    if not 0<=query<=end<len(bars):
        raise ValueError('Invalid closed interval')
    if band is None and query<89:
        return None
    body = [sorted((b['Open'],b['Close'])) for b in bars[:end+1]]
    if band is None:
        if band_kind=='body':
            hist=body[query-89:query+1]
        elif band_kind=='wick':
            hist=[(b['Low'],b['High']) for b in bars[query-89:query+1]]
        else:
            raise ValueError(band_kind)
        band=(min(a for a,b in hist),max(b for a,b in hist))
    marks=[sides(*v,band) for v in body]
    result=dict(band=list(band),query=query,end=end,first_outside=None,trip=None,
                both_endpoints=None,reentered=None,at_end=marks[-1])
    start=query+1
    for k in range(query+1,end+1):
        if not marks[k]:
            if result['trip'] and result['reentered'] is None:
                result['reentered']=k
            continue
        if k==query+1 or marks[k-1]!=marks[k]:
            start=k
        if result['first_outside'] is None:
            result['first_outside']=k
        if result['trip'] and result['both_endpoints']:
            continue
        high_lower=-float('inf')
        low_upper=float('inf')
        for i in range(k-2,start-1,-1):
            j=i+1
            if body[j][0]>high_lower:
                high_lower=body[j][0]
                above=j
            if body[j][1]<low_upper:
                low_upper=body[j][1]
                below=j
            common=(max(body[i][0],body[k][0]),min(body[i][1],body[k][1]))
            if common[0]>common[1]:
                continue
            if not result['trip'] and (high_lower>common[1] or low_upper<common[0]):
                mid=above if high_lower>common[1] else below
                result['trip']=dict(points=[i,mid,k],common=list(common),side=marks[k],start=start)
            top=max(body[i][1],body[k][1])
            bottom=min(body[i][0],body[k][0])
            if not result['both_endpoints'] and (high_lower>top or low_upper<bottom):
                mid=above if high_lower>top else below
                result['both_endpoints']=dict(points=[i,mid,k],side=marks[k],start=start)
    return result
