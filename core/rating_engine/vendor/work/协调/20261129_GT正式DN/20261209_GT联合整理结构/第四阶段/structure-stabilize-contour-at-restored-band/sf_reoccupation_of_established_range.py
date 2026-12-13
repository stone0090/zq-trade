"""Separate entry into an old range from a prior release of that range."""

def earlier_moves_rejected(bars, side, parent, outer_band, launch, at, prior_runs, occupancy, origin):
    start, end = parent
    reset = occupancy['reset_k']-1
    offset = origin['confirmed_at']
    sign = 1 if side=='long' else -1
    far = 'High' if sign>0 else 'Low'
    low, high = sorted(sign*x for x in occupancy['shared_area'])
    outer_low, outer_high = sorted(sign*x for x in outer_band)
    if not 0 <= start <= offset < reset <= end < launch <= at < len(bars):
        return None
    closes = [sign*row['Close'] for row in bars]
    highs = [sign*row[far] for row in bars]
    if any(price>outer_high for price in closes[start:launch]):
        return None
    if closes[at]<outer_low-occupancy['typical_range'] or closes[launch]>closes[at]:
        return None
    facts = []
    for a,b in prior_runs:
        if b>=launch:
            return None
        if a<start and b<=offset:
            facts.append({'range_k':[a+1,b+1],'state':'part_of_original_rotation_onset'})
            continue
        if start<a<=b<reset:
            previous_far = max(highs[start:a])
            outside = [i for i in range(a,b+1) if closes[i]>previous_far]
            if len(outside)!=1 or outside[-1]+1>=reset:
                return None
            i = outside[-1]
            if not (closes[i+1]<previous_far and closes[i+1]<outer_low):
                return None
            facts.append({'range_k':[a+1,b+1],'state':'single_earlier_excursion_with_next_close_back',
                          'brief_close_k':i+1,'reentry_k':i+2,'prior_extreme':previous_far*sign})
            continue
        if reset<a<=b<=end:
            if max(closes[a:b+1])>high or max(highs[a:b+1])>outer_low:
                return None
            if min(closes[a:b+1])>=low:
                return None
            back = [k for k in range(a,b+1) if low<=closes[k]<=high]
            if not any(j==i+1 and k==j+1 for i,j,k in zip(back,back[1:],back[2:])):
                return None
            facts.append({'range_k':[a+1,b+1],'state':'return_to_earlier_occupied_prices','reentered_k':[k+1 for k in back]})
            continue
        return None
    if not any(row['state']!='part_of_original_rotation_onset' for row in facts):
        return None
    return {'movement_interpretation':facts,'actual_outer_band':outer_band,'locked_parent':parent,
            'launch_k':launch+1,'closed_prefix_before_launch':launch,
            'latest_price_role':'approaching_existing_outer_area'}
