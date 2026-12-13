"""Check independent retests from completed trading and the next open."""

from statistics import median


def completed_revisit_at_open(bars, left, right, band, side):
    """Use only closed prices and the next retest's opening price."""
    previous, following = left[1], right[0]
    if not 24 <= previous < following < len(bars) or following-previous-1 < 6:
        return None
    sign = 1 if side=='long' else -1
    near = min(sign*value for value in band)
    far = 'High' if sign>0 else 'Low'
    unit = median(bar['High']-bar['Low'] for bar in bars[previous-24:previous])
    if unit<=0:
        return None
    isolated = bars[previous+1:following]
    if max(sign*bar[far] for bar in isolated) >= near-.5*unit:
        return None
    settled = min(
        (median(sign*bar['Close'] for bar in isolated[i:i+3]),i)
        for i in range(len(isolated)-2)
    )
    floor, sequence = settled
    opening = sign*bars[following]['Open']
    past_ceiling = max(sign*bar[far] for bar in isolated[-3:])
    if not (floor <= near-1.5*unit and opening >= floor+2*unit
            and past_ceiling < opening < near):
        return None
    return {'previous_touch_k':previous+1,'following_touch_k':following+1,
            'entirely_outside_band_k':[previous+2,following],
            'settled_body_closes_k':[previous+sequence+2,previous+sequence+4],
            'settled_close':floor*sign,'next_open':opening*sign,
            'prior_three_extreme':past_ceiling*sign,'typical_range':unit}


def count_independent_retests(bars, visits, end, side, band):
    from core.gt_platform_evidence import group_retests

    if not visits:
        return {'rounds':[], 'new_proofs':[], 'unknown':[]}
    groups = [[visits[0]]]
    proofs, unresolved = [], []
    for left,right in zip(visits,visits[1:]):
        baseline,_ = group_retests(bars,[left,right],end,side,band=band)
        if baseline is not None and len(baseline)==2:
            groups.append([right])
            continue
        alternative = completed_revisit_at_open(bars,left,right,band,side)
        if alternative:
            groups.append([right])
            proofs.append(alternative)
        else:
            groups[-1].append(right)
            if baseline is None:
                unresolved.append([left,right])
    return {'rounds':groups, 'new_proofs':proofs, 'unknown':unresolved}


def confirmed_outer_zone(bars, start, end, side, minimum):
    """Nominate an outer price band from separately completed reactions."""
    from pandas import DataFrame
    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.teacher_v3_momentum import active_phase, contact_roles

    if not 0 <= start < end < len(bars) or end-start+1<90:
        return None
    sign = 1 if side=='long' else -1
    kind,field = ('high','High') if sign>0 else ('low','Low')
    frame = DataFrame(bars[:end+1])
    turning_points = [set((k,role) for k,role,closed in confirmed_swings(frame, scale)[0]
                          if role==kind and start<=k<=closed<=end) for scale in SCALES]
    landmarks = set.intersection(*turning_points)
    if len(landmarks)<2:
        return None
    unit = median(row['High']-row['Low'] for row in bars[start:end+1])
    if unit<=0:
        return None
    upper = max(sign*bars[k][field] for k,_ in landmarks)
    # Start at observed extremes. Keep the closest workable lower boundary.
    levels = sorted({sign*row[field] for row in bars[start:end+1]
                     if upper-2*unit<=sign*row[field]<upper},reverse=True)
    for lower in levels:
        band = sorted([sign*lower,sign*upper])
        reset,contacts = active_phase(contact_roles(bars,band,start,end,side))
        if reset:
            continue
        visits = [item['span'] for item in contacts]
        record = count_independent_retests(bars,visits,end,side,band)
        if len(record['rounds'])>=minimum and record['new_proofs']:
            return {'span':[start,end],'band':band,'center':(band[0]+band[1])/2,
                    'landmarks':sorted(k for k,_ in landmarks),
                    'new_proofs':record['new_proofs'],'rounds':record['rounds']}
    return None
