"""Compute market-only price and reaction evidence from one frozen LK parent."""
import numpy as np


def quantile(a, values):
    return np.asarray(np.quantile(a, values), dtype=float)


DISTRIBUTION=("early_spread","late_spread","late_price_shift","midpoint_change","median_displacement",
              "late_range_change","early_full_body_range","late_full_body_range")
REACTION=("half_state_distance","outer_quarter_state_distance","body_transition_distance",
          "shared_two_way_levels","early_two_way_levels","late_two_way_levels","old_core_residence",
          "tail_core_residence","late_against_moves","actual_peak_change","actual_floor_change",
          "unrepaired_upper_loss","late_thin_trade","slow_price_path")


def price_occupancy(body, edges):
    prices=body.mean(axis=1)
    n_states=len(edges)+1
    result=np.bincount(np.searchsorted(edges,prices,side="right"),minlength=n_states)
    return result/len(body)


def actual_transitions(body, edges):
    opening,closing=np.searchsorted(edges,body,side="right").T
    n=len(edges)+1
    counts=np.zeros((n,n),float)
    np.add.at(counts,(opening,closing),1.)
    return counts/len(body)


def crossings(body, levels):
    # A level is crossed in both directions by within-bar trades. An opening
    # gap never counts as a trade from the last close to the next open.
    opening,closing=body.T
    up=(opening[:,None]<levels)&(closing[:,None]>=levels)
    down=(opening[:,None]>=levels)&(closing[:,None]<levels)
    return np.any(up,axis=0)&np.any(down,axis=0)


def total_variation(a,b):
    return float(np.abs(a-b).sum()/2)


def observations(bars, span, direction):
    if not span:
        return None
    left,right=span
    market=bars[left:right+1]
    if len(market)<16:
        return None
    unit=float(np.median([q["High"]-q["Low"] for q in market]))
    if unit<=0.:
        return None
    sign=1 if direction=="long" else -1
    data=sign*np.asarray([(q["Open"],q["Close"],q["High" if sign==1 else "Low"],
                          q["Low" if sign==1 else "High"]) for q in market])
    values=data[:,:2]
    mids=values.mean(axis=1)
    price_width=max(float(np.subtract(*quantile(mids,[.9,.1]))),unit)
    quants=np.array_split(values,4)
    earlier=np.vstack(quants[:2])
    later=np.vstack(quants[2:])
    first,middle,last=quants[0],quants[1],quants[3]
    old_mid=earlier.mean(axis=1)
    new_mid=later.mean(axis=1)
    origin=float(np.median(old_mid))
    edges=np.unique(quantile(old_mid,[.1,.25,.5,.75,.9]))
    if len(edges)<2:
        return None

    def spread(vals):
        return float(np.subtract(*quantile(vals,[.75,.25])))

    early_old=quantile(old_mid,[.25,.75])
    recent_old=quantile(last.mean(axis=1),[.25,.75])
    edge_a=quantile(first.mean(axis=1),[.25,.75])
    early_cross=crossings(earlier,edges)
    late_cross=crossings(later,edges)
    early_matrix=actual_transitions(earlier,edges)
    late_matrix=actual_transitions(later,edges)
    inside=(later.min(axis=1)>=early_old[0]-unit/2)&(later.max(axis=1)<=early_old[1]+unit/2)
    before=(earlier.min(axis=1)>=recent_old[0]-unit/2)&(earlier.max(axis=1)<=recent_old[1]+unit/2)
    extremes=np.array_split(data,4)
    terminal=extremes[-1]
    prior=np.vstack(extremes[:-1])
    tail_range=terminal[:,2]-terminal[:,3]
    relative=terminal[:,:2].mean(axis=1)
    delta=np.diff(relative)
    previous_rise=np.max(prior[:,:2].min(axis=1))
    last_rise=np.max(terminal[:,:2].min(axis=1))
    late_low=float(np.quantile(terminal[:,3],.25))
    early_low=float(np.quantile(earlier.min(axis=1),.25))
    # Prior excursion needs actual full bodies above the old top. A single
    # historical wick cannot set the price for the terminal failure measure.
    old_high=float(np.quantile(earlier.max(axis=1),.75))
    higher=np.any(prior[:,:2].min(axis=1)>old_high)
    lower=np.max(terminal[:,:2].max(axis=1))<old_high

    unordered=[
        spread(old_mid)/price_width,spread(new_mid)/price_width,
        (np.median(new_mid)-origin)/price_width,
        (float(np.median(last.mean(axis=1)))-float(np.median(first.mean(axis=1))))/price_width,
        (np.median(last[:,1])-np.median(middle[:,1]))/price_width,
        np.median(tail_range)/unit,
        np.median(np.abs(earlier[:,1]-earlier[:,0]))/unit,
        np.median(np.abs(later[:,1]-later[:,0]))/unit,
    ]
    ordered=[
        total_variation(price_occupancy(earlier,edges),price_occupancy(later,edges)),
        total_variation(price_occupancy(first,edges),price_occupancy(last,edges)),
        total_variation(early_matrix,late_matrix),
        np.mean(early_cross&late_cross),np.mean(early_cross),np.mean(late_cross),
        np.mean(inside),np.mean(before),
        np.mean(last[:,1]<last[:,0]),(last_rise-previous_rise)/price_width,
        (late_low-early_low)/price_width,
        float(higher and lower),
        float(np.mean((terminal[:,:2].max(axis=1)<edge_a[0])|(terminal[:,:2].min(axis=1)>edge_a[1]))),
        float((relative[-1]-relative[0])/max(unit,np.abs(delta).sum())),
    ]
    return [float(x) for x in unordered],[float(x) for x in ordered]
