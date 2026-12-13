"""Market-only terminal-zone measurement with an equal-duration past comparison."""
from itertools import combinations, groupby
from math import ceil, sqrt
from pathlib import Path

import numpy as np

# Use the pinned market segmentation shared by the earlier LK versions.
SEGMENT_SOURCE = Path(__file__).resolve().parents[4] / "模块化研究/LK尾部实体集中段独立定位/实体中点分段.py"



def runs(values, predicate):
    spans=[]
    i=0
    for state,block in groupby(values):
        length=sum(1 for _ in block)
        if predicate(state):
            spans.append((i,i+length-1))
        i+=length
    return spans


def terminated_revisit(bars,window,direction):
    a,b=window
    n=b-a+1
    scale=ceil(sqrt(n))
    episodes=max(2,ceil(scale/2))
    selected=bars[a:b+1]
    values=np.array([(v["Open"],v["Close"]) for v in selected])
    unit=float(np.median([v["High"]-v["Low"] for v in selected]))
    if unit<=0:
        return dict(status="zero_range")
    mids=values.mean(axis=1)
    band_lo,band_hi=np.quantile(mids[-scale:],[.25,.75])+np.array([-.5,.5])*unit
    touches=((values>=band_lo)&(values<=band_hi)).any(axis=1)
    completely_out=(values.max(axis=1)<band_lo)|(values.min(axis=1)>band_hi)
    separations=[(p,q) for p,q in runs(completely_out.tolist(),bool) if q-p+1>=episodes]
    if not separations:
        return dict(status="no_confirmed_departure")
    departure,away_end=separations[-1]
    previous=np.flatnonzero(touches[:departure])
    later=np.flatnonzero(touches[away_end+1:])+away_end+1
    if len(later)<episodes or b-(a+int(later[0]))+1<scale:
        return dict(status="no_sustained_terminal_revisit")
    if len(previous)<episodes:
        return dict(status="no_established_prior_trade_at_terminal_level")
    # The earlier interval is the last supported visit after the previous
    # independent departure. Its final observed contact is the actual break.
    old_limit=max((end+1 for _,end in separations[:-1] if end<previous[-1]),default=0)
    before=previous[previous>=old_limit]
    if len(before)<episodes:
        return dict(status="prior_visit_too_short")
    anchors=[[a+int(before[0]),a+int(before[-1])],
             [a+departure,a+away_end],[a+int(later[0]),b]]
    assert anchors[0][1]<anchors[1][0]<=anchors[1][1]<anchors[2][0]
    return dict(status="measured",band=[float(band_lo),float(band_hi)],anchors=anchors,
                prior_actual_touches=len(before),late_actual_touches=len(later),
                direction=direction,minimum_visit_support=episodes)


def overlap(a,b):
    intersection=max(0,min(a[1],b[1])-max(a[0],b[0])+1)
    return intersection/(max(a[1],b[1])-min(a[0],b[0])+1)


def read_phase(bars, spans, side):
    sign=1 if side=="long" else -1
    start,end=spans[0][0],spans[-1][1]
    assert 0<=start<end<len(bars) and all(a<=b for a,b in spans)
    reference=bars[start:end+1]
    unit=float(np.median([b["High"]-b["Low"] for b in reference]))
    if unit<=0:
        return dict(role="no_unit")
    figures=[sign*np.asarray([(q["Open"]+q["Close"])/2 for q in bars[a:b+1]]) for a,b in spans]
    left,mid,late=[np.quantile(x,[.25,.50,.75]) for x in figures]
    n=ceil(sqrt(len(reference)))
    early_overlap=min(left[2],late[2])-max(left[0],late[0])
    middle_gap=min(left[0],late[0])-mid[2]
    independent_middle=(len(figures[1])>=n and early_overlap>=0 and middle_gap>=unit)
    ordered_terminal=np.asarray([np.median(s) for s in np.array_split(figures[2],3)])
    increasing=bool(len(figures[2])>=n and np.all(np.diff(ordered_terminal)>0)
                    and ordered_terminal[-1]-ordered_terminal[0]>=unit)
    last_distance=late[0]-left[2]
    shifted=bool(len(figures[2])>=n and last_distance>=unit)
    if independent_middle:
        role="interior_independent_dwell"
    elif increasing:
        role="terminal_advance_in_parent"
    elif shifted:
        role="late_mode_in_parent"
    elif early_overlap>=0:
        role="same_range_local_disturbance"
    else:
        role="unresolved"
    return dict(role=role,spans=spans,normal_range=unit,minimum_duration=n,
                outer_overlap=float(early_overlap),adverse_middle_gap=float(middle_gap),
                favorable_terminal_gap=float(last_distance),terminal_block_centers=ordered_terminal.tolist(),
                independent_middle=bool(independent_middle),terminal_advancing=increasing,terminal_shifted=shifted)


def candidate_spans(bars, parent, segments):
    start, end = parent
    breaks = sorted({start, end + 1} | {left for left, _ in segments(bars, parent)["segments"]})
    minimum = ceil(sqrt(end - start + 1))
    return {((left, middle-1), (middle, late-1), (late, end))
            for left, middle, late in combinations(breaks[:-1], 3)
            if min(middle-left, late-middle, end+1-late) >= minimum}


def price_history(bars,begin,stop,terminal_band):
    assert begin<=stop
    values=np.asarray([(b["Open"],b["Close"]) for b in bars[begin:stop+1]])
    typical=float(np.median([b["High"]-b["Low"] for b in bars[begin:stop+1]]))
    terminal_mid=sum(terminal_band)/2
    radius=(terminal_band[1]-terminal_band[0])/2
    if typical <= 0 or radius <= 0:
        return dict(status="no_unit")
    minimum=ceil(sqrt(len(values)))
    basis=sorted({float(p) for bar in values for p in bar}|{terminal_mid})

    def measure(mid):
        mask=((values>=mid-radius)&(values<=mid+radius)).any(axis=1)
        episodes=runs(mask.tolist(),bool)
        longest=max(episodes,key=lambda span:(span[1]-span[0]+1,span[1]),default=None)
        return (int(mask.sum()),0 if longest is None else longest[1]-longest[0]+1,longest)

    local=measure(terminal_mid)
    supported=[(measure(mid),mid) for mid in basis if abs(mid-terminal_mid)>=2*radius]
    best=max(supported,key=lambda q:(q[0][0],q[0][1],-abs(q[1]-terminal_mid)),default=None)
    if not best:
        return dict(status="no_separate_price_center",local_support=local[0])
    (count,stay,episode),center=best
    explains=(count>local[0] and stay>=minimum and count>=minimum)
    return dict(status="measured",prior_count=len(values),unit=typical,
                terminal_historical_touches=local[0],separate_historical_touches=count,
                longest_terminal_prior_stay=local[1],longest_separate_prior_stay=stay,
                min_run=minimum,prior_band=[center-radius,center+radius],terminal_band=terminal_band,
                last_span=[begin+k for k in episode] if episode else None,independent_prior=explains)


def select(bars,span,side,candidates,control):
    if control["status"]!="measured":
        return dict(status=control["status"],alternate=None)
    begin=span[0]
    before=control["anchors"][1][0]-1
    record=price_history(bars,begin,before,control["band"])
    if not record.get("independent_prior"):
        return dict(status="no_stronger_prior_range",new=record,alternate=None)
    anchors=[record["last_span"],*control["anchors"][1:]]
    options=[]
    for phase_spans in candidates:
        scores=[overlap(s,t) for s,t in zip(phase_spans,anchors,strict=True)]
        options.append((min(scores),sum(scores),phase_spans))
    best=max(options,default=None)
    if not best or best[0]<.5:
        return dict(status="new_anchor_not_represented",alternate=None,new=record,
                    anchors=anchors,best=best)
    result=read_phase(bars,best[2],side)
    return dict(status="measured",alternate=result,new=record,best=best,anchors=anchors)


def coverage(bars, parent, terminal):
    """Compare body endpoints by equal length at one fixed terminal price band."""
    a, b = parent
    start, end = terminal
    assert a <= start <= end == b
    unit = np.median([bar["High"]-bar["Low"] for bar in bars[a:b+1]])
    length = end-start+1
    if length < 3 or not unit or start-a < length:
        return None
    body = np.asarray([(bar["Open"],bar["Close"]) for bar in bars[a:b+1]])
    q25,q75 = np.quantile(body[-length:].mean(axis=1), [.25,.75])
    floor,roof = q25-unit/2,q75+unit/2
    inside = (body >= floor) & (body <= roof)
    contacts = inside.any(axis=1)
    resident = inside.all(axis=1)

    def density(arr, width):
        kernel = np.ones(width, dtype=int)
        return np.convolve(arr.astype(int), kernel, "valid")

    measures = {}
    for scale in sorted({length, ceil(length/2)}):
        split = start-a
        windows = density(resident[:split],scale)
        touch_windows = density(contacts[:split],scale)
        recent = density(resident[split:],scale)
        recent_touches = density(contacts[split:],scale)
        body_demand = int(np.min(recent))
        touch_demand = int(np.min(recent_touches))
        possible = (windows >= body_demand) & (touch_windows >= touch_demand)
        strict = (windows >= int(np.max(recent))) & (touch_windows >= int(np.max(recent_touches)))
        accepted = np.flatnonzero(possible)
        latest = -scale
        separate = []
        # Non-overlapping stretches count separately. Repeated shifted
        # windows over one actual episode should never inflate support.
        for i in accepted:
            if i >= latest+scale:
                separate.append(int(i))
                latest = i
        measures[str(scale)] = dict(old_best_body=int(windows.max()), old_best_touch=int(touch_windows.max()),
            recent_body_min=body_demand, recent_body_max=int(recent.max()),
            recent_touch_min=touch_demand,recent_touch_max=int(recent_touches.max()),
            supports_even_weakest=len(separate),supports_strongest=int(strict.sum()),
            earlier_starts=[i+a for i in separate])
    return dict(terminal=terminal,band=[float(floor),float(roof)],scales=measures)


def propose(result):
    relative = result.get("coverage")
    if not relative:
        return False
    # A distinct durable terminal zone must exceed known old residence
    # even on the shorter of the two equal-length comparisons.
    shorter = min(relative["scales"],key=int)
    support = relative["scales"][shorter]
    return support["recent_body_min"]>0 and not support["supports_even_weakest"]


def read_terminal(bars, parent, side, segments):
    if not parent:
        return dict(parent=None, alternate=None, coverage=None)
    anchors = terminated_revisit(bars, parent, side)
    choices = candidate_spans(bars, parent, segments)
    moved = select(bars, parent, side, choices, anchors)
    shape = moved.get("alternate")
    observed = coverage(bars, parent, shape["spans"][-1]) if shape and shape.get("terminal_shifted") else None
    return dict(parent=parent, alternate=moved, coverage=observed)
