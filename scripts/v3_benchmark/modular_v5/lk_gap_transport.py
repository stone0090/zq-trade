"""Opening-gap share of observed motion after the frozen minimum hypothesis.

The minimum is inherited from the14-fact observation, not certified as the
head or shoulder start. Gaps and body movement are measured separately. No
movement returns a documented zero convention, never a concentration grade.
"""
FIELD='posthead_gap_transport_share'


def motion(bars,start,end):
    if not 1<=start<=end<len(bars):raise ValueError('Closed post-minimum range with a preceding close required')
    gaps=sum(abs(bars[i]['Open']-bars[i-1]['Close']) for i in range(start,end+1))
    bodies=sum(abs(bars[i]['Close']-bars[i]['Open']) for i in range(start,end+1))
    total=gaps+bodies
    return dict(value=float(gaps/total) if total else 0.,fraction_defined=bool(total),gap_motion=float(gaps),
        body_motion=float(bodies),bars=end-start+1,span=[start,end],meaning='Motion composition only, not a contour grade')


def append(observed,bars):
    if observed is None:return None
    start=observed['head']+1;end=observed['span'][1]
    if len(observed['facts'])!=14:raise ValueError('Expected frozen14 LK observations')
    result=motion(bars,start,end)
    return {**observed,'facts':{**observed['facts'],FIELD:result['value']},'gap_transport':result}
