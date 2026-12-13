"""Market facts about one already selected PT band, before the actual launch."""
from statistics import median


def bounded(rows, window, at, direction, band, launch, observer):
    a,z=window
    q=min(z,launch-1,at)
    if q-a<6:
        return None
    sign=1 if direction=='long' else -1
    frame=[(sign*b['Open'],sign*b['Close'],
            sign*b['High' if sign==1 else 'Low'],
            sign*b['Low' if sign==1 else 'High']) for b in rows[a:q+1]]
    scale=median(h-l for _,_,h,l in frame[-64:])
    if not scale>0:
        return None
    lo,hi=sorted(sign*x for x in band)
    center=(lo+hi)/2
    epsilon=scale*1e-8
    data=[dict(Open=o,Close=c,High=h,Low=l) for o,c,h,l in frame]
    facts=observer(data,(lo,hi),scale)
    current=[event for event in facts['standard'] if event['era']==facts['final_era']]
    current_peaks=[event['peak'] for event in current]
    past=facts['releases']
    # A later release can reset the ownership of earlier contacts.
    phase=past[-1]['start'] if past else 0
    body_cross=[i for i,(o,c,_,_) in enumerate(frame)
                if min(o,c)<lo-epsilon and max(o,c)>hi+epsilon]
    contacts=[i for i,(_,_,h,l) in enumerate(frame) if h>=lo-epsilon and l<=hi+epsilon]
    if not contacts:
        return None
    departure=[(frame[p][2]-frame[e['away']][1])/scale for p,e in zip(current_peaks,current)]
    centering=[abs(frame[p][2]-center)/scale for p in current_peaks]
    bodies=[max(frame[i][0],frame[i][1]) for e in current for i in e['contacts']]
    longest_gap=max((b-a for a,b in zip(current_peaks,current_peaks[1:])),default=0)
    features=dict(
        completed=min(len(current),6),
        retained_fraction=len(current)/max(1,len(facts['standard'])),
        body_cross_in_phase=min(sum(i>=phase for i in body_cross),6),
        releases=min(len(past),4),
        pending=bool(facts['pending']),
        depth_median=median(departure) if departure else 0.,
        depth_weakest=min(departure,default=0.),
        peak_center_distance=median(centering) if centering else 0.,
        body_support_fraction=sum(lo-epsilon<=v<=hi+epsilon for v in bodies)/max(1,len(bodies)),
        last_contact_age=(len(frame)-1-contacts[-1])/len(frame),
        longest_between_reactions=longest_gap/len(frame),
        outer_body_fraction=sum((o+c)/2>hi+epsilon for o,c,_,_ in frame)/len(frame),
    )
    return dict(band=list(band), prelaunch=[a,q], launch=launch,
                direction=direction, counted_peaks=[p+a for p in current_peaks],
                body_cross=[j+a for j in body_cross],features=features)
