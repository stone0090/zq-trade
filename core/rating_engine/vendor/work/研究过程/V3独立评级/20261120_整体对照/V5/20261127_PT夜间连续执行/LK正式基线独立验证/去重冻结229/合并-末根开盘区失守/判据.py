"""Read aligned trading dates and actual terminal failure from price data only."""
from itertools import groupby

import numpy as np


def earlier_sessions(bars, span, side):
    if not span:
        return dict(reason="no_parent")
    left,right=span
    quotes=bars[left:right+1]
    unit=float(np.median([r["High"]-r["Low"] for r in quotes]))
    if unit<=0:
        return dict(reason="no_quote_unit")
    sign=1 if side=="long" else -1
    sessions=[]
    start=left
    for _,group in groupby(quotes,key=lambda row:row["time"][:10]):
        packed=list(group)
        if packed:
            stop=start+len(packed)-1
            bodies=sign*np.asarray([[q["Open"],q["Close"]] for q in packed])
            highs=sign*np.asarray([q["High" if side=="long" else "Low"] for q in packed])
            sessions.append(dict(range=[start,stop],body=bodies,upper=highs))
            start=stop+1
    if len(sessions)<5:
        return dict(reason="too_few_observed_sessions",count=len(sessions))
    previous=sessions[:-2]
    terminal=sessions[-2:]
    preceding=np.vstack([g["body"] for g in previous])
    old_center,earlier_edge = np.quantile(preceding.mean(axis=1),[.5,.75])
    old_approach=[s["range"] for s in previous if np.count_nonzero(s["body"].min(axis=1)>=earlier_edge)>=2]
    after=[]
    for s in terminal:
        med=float(np.median(s["body"].mean(axis=1)))
        high=float(s["upper"].max())
        last=float(s["body"][-1,-1])
        after.append(dict(range=s["range"],median=med,outer=high,close=last))
    # Median of each session prevents an old intraday wick or a late isolated
    # candle from certifying that price resumed the prior shoulder.
    failed_return=len(old_approach)>=2 and all(x["median"]<old_center and x["outer"]<earlier_edge for x in after)
    beyond_noise=bool(failed_return and (earlier_edge-after[-1]["outer"])>=unit
                      and after[-1]["close"]<old_center)
    return dict(reason="measured",span=span,earlier_approaches=old_approach,terminal=after,
                typical_range=unit,old_center=float(old_center),old_edge=float(earlier_edge),
                failed_return=bool(failed_return),failed_beyond_noise=beyond_noise)


def session_retreat(bars, side, setup):
    if setup["reason"]!="measured":
        return dict(reason=setup["reason"])
    a,b=[x["range"] for x in setup["terminal"]]
    first=bars[a[0]:a[1]+1]
    last=bars[b[0]:b[1]+1]
    if min(len(first),len(last))<2:
        return dict(reason="unconfirmed_short_session")
    sign=1 if side=="long" else -1
    unit=setup["typical_range"]
    previous=np.asarray([(x["Open"],x["Close"],x["High" if sign==1 else "Low"],x["Low" if sign==1 else "High"]) for x in first])*sign
    current=np.asarray([(x["Open"],x["Close"],x["High" if sign==1 else "Low"],x["Low" if sign==1 else "High"]) for x in last])*sign
    middle=setup["old_center"]
    prior_body_min=float(previous[:,:2].min())
    prior_body_median=float(np.median(previous[:,:2].mean(axis=1)))
    latest_body_median=float(np.median(current[:,:2].mean(axis=1)))
    previously_accepted=prior_body_median>=middle and len(setup["earlier_approaches"])>=2
    later_below_mid=float(current[-1,1])<middle and latest_body_median<middle
    broken_floor=float(current[-1,1])<prior_body_min
    lost_last=bool(previously_accepted and later_below_mid and broken_floor and
                   float(current[:,2].max())<float(previous[:,2].max()))
    below_wick=float(current[-1,1])<float(previous[:,3].min())
    far_loss=float(prior_body_median-latest_body_median)>unit
    return dict(reason="measured",previous=a,last=b,prior_body_min=prior_body_min,
                prior_body_median=prior_body_median,last_body_median=latest_body_median,
                before_high=float(previous[:,2].max()),last_high=float(current[:,2].max()),
                before_wick_low=float(previous[:,3].min()),last_close=float(current[-1,1]),
                departure=lost_last,departure_and_old_wick=bool(lost_last and below_wick),
                departure_and_closing_shift=bool(lost_last and far_loss))


def observe(bars, parent, side):
    setup = earlier_sessions(bars, parent, side)
    if setup["reason"] != "measured":
        return dict(comparison=setup["reason"], loss=False, proposal=False)
    earlier, late = (item["range"] for item in setup["terminal"])
    length = min(earlier[1] - earlier[0] + 1, late[1] - late[0] + 1)
    if length < 2:
        return dict(comparison="too_few_comparable_bars", loss=False, proposal=False)
    aligned = dict(setup, terminal=[
        dict(day, range=[bounds[0], bounds[0] + length - 1])
        for day, bounds in zip(setup["terminal"], (earlier, late), strict=True)
    ])
    retreat = session_retreat(bars, side, aligned)
    if not (retreat["departure_and_old_wick"] and retreat["departure_and_closing_shift"]):
        return dict(comparison="measured", loss=False, proposal=False)
    left, right = retreat["last"]
    if right != parent[1]:
        return dict(comparison="no_aligned_endpoint", loss=False, proposal=False)
    opening, final = bars[left], bars[right]
    if side == "long":
        opening_edge, final_extreme = opening["Low"], final["High"]
    else:
        opening_edge, final_extreme = -opening["High"], -final["Low"]
    loss = final_extreme < opening_edge
    return dict(comparison="measured", loss=loss, proposal=loss, opening_edge=opening_edge,
                final_extreme=final_extreme, matched_bars=length)
