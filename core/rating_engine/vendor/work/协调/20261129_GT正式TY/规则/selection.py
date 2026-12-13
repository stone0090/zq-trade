from math import isclose
from statistics import median

PASSING={'A','B','S'}

ARMS=('settled_after_arrival','gap_already_departed','two_closes_on_new_level')

def range_of(bars, side):
    quotes=[side*r[k] for r in bars for k in ('Open','Close')]
    return min(quotes),max(quotes)

def contains(area, inner):
    return all(a<=b or isclose(a,b,rel_tol=1e-10) for a,b in
               ((area[0],inner[0]),(inner[1],area[1])))

def proposals(market, current, frame, predict):
    """Use only frozen bars, the incumbent grade, and the inherited TY model."""
    grades=current['grades']
    if (grades['dl']!='S' or grades['sf']!='2nd' or grades['ty'] not in ('A','B')
            or any(grades[k] not in PASSING for k in ('pt','lk'))):
        return {}
    bars=market['bars']
    launch=frame['launch']
    assert launch<=current['bar']
    if launch<40:
        return {}
    candidates=frame['candidates']
    selected=candidates[frame['legacy_index']]
    left,right=selected['span']
    length=right-left+1
    gap=launch-right-1
    sign=1 if current['direction']=='long' else -1
    answers={}

    # A downward or upward arrival whose body contains the later four-bar
    # tail is a transition into its price layer. Check only when the original
    # B window includes the arrival and bars from before it.
    if grades['ty']=='B' and gap==0 and left<launch-5:
        a=launch-5
        arrive=bars[a]
        old=bars[a-3:a]
        tail=bars[a+1:launch]
        origin=arrive['Open']
        destination=arrive['Close']
        opposite_break=(
            destination<min(b['Low'] for b in old) if sign==1
            else destination>max(b['High'] for b in old))
        landed=contains(range_of([arrive],sign),range_of(tail,sign))
        if opposite_break and landed:
            chosen=next(i for i,c in enumerate(candidates) if c['span']==[a+1,launch-1])
            target=predict(candidates[chosen]['facts14'])
            if target=='A':
                answers['settled_after_arrival']=dict(ty=target,index=chosen,launch=launch,
                     window=candidates[chosen]['span'],arrival=a,origin=origin,close=destination)

    # A permitted idle bar cannot already be a body wholly beyond the tail in
    # the proposed direction. Re-evaluate continuous windows with four bars.
    if grades['ty']=='A' and gap==1 and length==3:
        sep=bars[right+1]
        edge=range_of(bars[left:right+1],sign)[1]
        lo,hi=range_of([sep],sign)
        if lo>edge and sign*(sep['Close']-sep['Open'])>0:
            options=[i for i,c in enumerate(candidates) if c['span'][1]==launch-1
                     and c['span'][1]-c['span'][0]+1>=4]
            chosen=max(options,key=lambda i:candidates[i]['strength'])
            target=predict(candidates[chosen]['facts14'])
            if target=='C':
                answers['gap_already_departed']=dict(ty=target,index=chosen,launch=launch,
                     window=candidates[chosen]['span'],gap=right+1,old_edge=edge,gap_body=[lo,hi])

    # When only four bars were considered mature, the last two strong closes
    # can establish a different level, without two further closes at the new level.
    if grades['ty']=='A' and gap==0 and length==4:
        early=bars[left:left+2]
        first,second=bars[left+2:launch]
        edge=range_of(early,sign)[1]
        if (sign*first['Close']>edge and min(sign*second[k] for k in ('Open','Close'))>edge
                and sign*(second['Close']-first['Close'])>0
                and sign*(first['Close']-first['Open'])>0
                and sign*(second['Close']-second['Open'])>0):
            answers['two_closes_on_new_level']=dict(ty='C',index=None,launch=launch,
                 window=[left,right],early_edge=edge,late_closes=[first['Close'],second['Close']])
    return answers
