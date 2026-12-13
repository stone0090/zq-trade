"""Market-only tests of whether the 90-bar boundary is in the incumbent balance."""
from statistics import median


def quantile(rows, pos):
    data=sorted(rows)
    p=pos*(len(data)-1)
    i=int(p)
    return data[i]+(p-i)*(data[min(i+1,len(data)-1)]-data[i])


def layer_evidence(bars, end, window):
    boundary=end-89
    if window is None or boundary<12 or window[0]<=boundary:
        return {}
    scale=median(b['High']-b['Low'] for b in bars[boundary:end+1])
    if scale<=0:
        return {}
    mid=[(b['Open']+b['Close'])/2 for b in bars]
    closed=[b['Close'] for b in bars]
    first=window[0]
    departure=[]
    isolated=[]
    final_layer=[]
    for sign in (1,-1):
        price=[sign*x for x in mid]
        prior=price[boundary-8:boundary+4]
        # Price paid in the two halves of the proposed older stage.
        edge=quantile(prior,.75)
        for j in range(boundary+1,end-7):
            current=price[j:end+1]
            lead=price[j-12:j]
            recent=price[j:j+4]
            if sign*closed[j]<=max(lead) or min(recent)<=max(lead):
                continue
            after_gap=(bars[j]['Low']>bars[j-1]['High'] if sign==1
                       else bars[j]['High']<bars[j-1]['Low'])
            baseline=max(lead)
            q=quantile(current,.25)
            low=min(current)
            if q > baseline and (after_gap or low > baseline):
                departure.append({'bar':j,'side':sign,'gap':after_gap,'age':end-j+1,
                                  'separation':(q-baseline)/scale,'no_return':(low-baseline)/scale,
                                  'opening_gap':sign*(bars[j]['Open']-closed[j-1])/scale})
        # Whether the paid price around the 90-bar boundary remains out of the current balance.
        extents=price[first:end+1]
        if not extents:
            continue
        gap=(quantile(extents,.25)-edge)/scale
        adverse=[i for i in range(first,end+1) if price[i]<=edge]
        duration=end-(adverse[-1] if adverse else first-1)
        isolated.append({'side':sign,'gap':gap,'last_return':adverse[-1] if adverse else None,
                         'duration':duration,'share':sum(x>edge for x in extents)/len(extents),
                         'full_gap':(min(extents)-edge)/scale})
        thirds=[price[boundary+i:boundary+i+30] for i in (0,30,60)]
        thirds=[median(part) for part in thirds]
        final_layer.append({'side':sign,'trend':min(b-a for a,b in zip(thirds,thirds[1:]))/scale,
                            'change':(thirds[-1]-thirds[0])/scale})
    return {'boundary':boundary,'selected':first,'departure':departure,
            'boundary_to_selected':isolated,'third_close_medians':final_layer}
