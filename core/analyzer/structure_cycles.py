"""Recover earlier price cycles omitted by a tight suffix candidate.

This is an automatic price-geometry proposal, not teacher-verified boundaries.
A local ATR directional-change swing is evaluated at several scales. No dates,
fixed percentage cap, 90-bar qualification or fixed pre-touch buffer selects it.
"""
import numpy as np
from core.utils.helpers import calc_atr
from core.analyzer.platform import analyze_platform, _find_best_candidate
from core.analyzer.structure import measure_explicit_structure

POLICY = 'price-cycle-adaptive-v5'
SCALES = (1., 1.5, 2.)


def confirmed_swings(frame, factor=1.):
    """Return pivots and their confirmation times, using only this prefix."""
    close = frame.Close.to_numpy(dtype=float)
    atr = calc_atr(frame).to_numpy(dtype=float)
    pivots=[]; direction=0; low=high=0
    for i in range(1,len(close)):
        threshold = atr[i]*factor
        if not np.isfinite(threshold) or threshold <= 0:
            continue
        if direction == 0:
            if close[i] < close[low]:low=i
            if close[i] > close[high]:high=i
            if close[i]-close[low] >= threshold:
                pivots.append((low,'low',i));high=i;direction=1
            elif close[high]-close[i] >= threshold:
                pivots.append((high,'high',i));low=i;direction=-1
        elif direction == 1:
            if close[i] >= close[high]:high=i
            elif close[high]-close[i] >= threshold:
                pivots.append((high,'high',i));low=i;direction=-1
        else:
            if close[i] <= close[low]:low=i
            elif close[i]-close[low] >= threshold:
                pivots.append((low,'low',i));high=i;direction=1
    return pivots,atr


def _phase_reset(frame, seed, pivots, atr, low, high, side):
    """Separate an established outside episode from a temporary crossing.

    A confirmed opposite-side return establishes a changed role. A large
    excursion can establish a release even without a small return pivot on
    its way out (the old detector missed exactly that case). Scale comes from
    the observed candidate's range and local noise, never 90 bars or a date.
    """
    opposite = 'low' if side == 'resistance' else 'high'
    width = max(seed.range_high - seed.range_low, 0.)
    reset = 0
    evidence = []
    recent = [float(frame.Close.iloc[i]) for i, _, _ in pivots
              if i >= seed.structure_start_idx]
    local_legs = np.abs(np.diff(recent))
    cycle_size = max(float(np.median(local_legs)) if len(local_legs) else 0.,
                     float(np.nanmedian(atr[seed.structure_start_idx:])))
    for idx, kind, confirmation in pivots:
        if idx > seed.structure_start_idx or confirmation > seed.structure_end_idx:
            continue
        close = float(frame.Close.iloc[idx])
        distance = close - high if side == 'resistance' else low - close
        noise = float(atr[idx])
        changed_role = kind == opposite and distance > noise
        released = distance > max(width, 2 * noise)
        if changed_role or released:
            reset = max(reset, confirmation)
            evidence.append(dict(pivot_idx=idx, confirmation_idx=confirmation,
                                 changed_role=bool(changed_role), released=bool(released)))
    # A whole completed cycle at a different price regime also separates
    # episodes. One deep head or one crossing bar is insufficient. Compare
    # both legs with the current completed swing size, symmetrically for long
    # and short; this excludes an old distant range across a later release.
    for a, b, c in zip(pivots, pivots[1:], pivots[2:]):
        if c[0] >= seed.structure_start_idx:
            continue
        values = [float(frame.Close.iloc[p[0]]) for p in (a, b, c)]
        noise = float(np.nanmedian(atr[a[0]:c[2]+1]))
        center = float(np.mean(values))
        outside = ((min(values) > seed.range_high and center > seed.range_high + noise)
                   or (max(values) < seed.range_low and center < seed.range_low - noise))
        amplitude = min(abs(values[1]-values[0]), abs(values[2]-values[1]))
        if outside and amplitude >= cycle_size:
            reset = max(reset, c[2])
            evidence.append(dict(pivot_idx=c[0], confirmation_idx=c[2],
                                 separate_cycle=True, amplitude=amplitude,
                                 current_cycle_size=cycle_size))
    return reset, [event for event in evidence if event['confirmation_idx'] == reset]


def _separate_inner_range(frame, pivots, atr, a, b, boundary, side):
    """Two completed inner returns establish a different price unit.

    One deep head is not a new unit. Require repeated completed cycles wholly
    beyond the other current returns' origins, at the observed local swing
    scale. No bar-gap limit, date, percentage or required DL grade is used.
    """
    inner=[p for p in pivots if a < p[0] < b and p[2] < b]
    origin_kind='low' if side=='resistance' else 'high'
    cycles=[]
    for first,middle,last in zip(inner,inner[1:],inner[2:]):
        if first[1]!=origin_kind or last[1]!=origin_kind:continue
        if cycles and first[0] < cycles[-1]['end_idx']:continue
        beyond=all((float(frame.Close.iloc[p[0]]) < boundary-float(atr[p[0]])
                    if side=='resistance' else
                    float(frame.Close.iloc[p[0]]) > boundary+float(atr[p[0]]))
                   for p in (first,middle,last))
        if beyond:
            cycles.append(dict(start_idx=first[0],end_idx=last[0],
                               confirmed_at=last[2]))
    return cycles if len(cycles)>=2 else []


def _cycle_proposal(frame, seed, platform, side, factor, *, phase=False,
                    swing_data=None, phase_floor=None, inner_swing_data=None):
    low,high = (getattr(platform,side+'_zone_'+key) for key in ('low','high'))
    price = getattr(platform,side+'_price')
    if not 0 < low <= high or price <= 0:return None
    start=seed.structure_start_idx
    # Do not attach an earlier episode across a complete body on the opposite
    # side of this level. Existing penetrations INSIDE the seed remain intact.
    pivots,atr = swing_data if swing_data is not None else confirmed_swings(frame,factor)
    resets = []
    if phase:
        reset, resets = _phase_reset(frame, seed, pivots, atr, low, high, side)
        if phase_floor is not None and phase_floor[0] > reset:
            reset, resets = phase_floor
        # The old suffix can leave the earlier tests just outside a very tight
        # wick cluster. Use local candle noise to search the same price band;
        # the chosen band is carried into full PT remeasurement afterwards.
        slack = float(np.nanmedian(atr[start:])) * .5
        low -= slack
        high += slack
    else:
        before=frame.iloc[:start]
        wrong=(np.minimum(before.Open,before.Close)>high if side=='resistance'
               else np.maximum(before.Open,before.Close)<low)
        invalid=np.flatnonzero(wrong.to_numpy());reset=int(invalid[-1])+1 if len(invalid) else 0
    wanted='high' if side=='resistance' else 'low'
    events=[]
    for j in range(1,len(pivots)):
        idx,kind,confirmation=pivots[j];origin,_,_=pivots[j-1]
        if kind!=wanted or confirmation<reset:continue
        if origin < reset:
            if not phase:
                continue
            # The confirmed phase boundary may lie inside a coarse approach
            # leg. Exclude the old part, not the later contact as well.
            origin = reset
        leg=frame.iloc[origin:confirmation+1]
        wick=leg.High if side=='resistance' else leg.Low
        valid_close=leg.Close<=price if side=='resistance' else leg.Close>=price
        approach=float(frame.Close.iloc[origin]) < low if side=='resistance' else float(frame.Close.iloc[origin]) > high
        if not approach:continue
        hits=np.flatnonzero(((wick>=low)&(wick<=high)&valid_close).to_numpy())
        if not len(hits):continue
        # The first observed contact starts the event. Choosing the wick
        # nearest the line can move that start many bars into the same leg.
        touch=origin+int(hits[0] if phase else hits[np.argmin(abs(wick.iloc[hits].to_numpy()-price))])
        if events and touch<=events[-1]['confirmation_idx']:
            continue
        events.append(dict(touch_idx=touch,pivot_idx=idx,origin_idx=origin,
                           confirmation_idx=confirmation,pivot_position=j))
    # A later return to the same price does not join two independent units.
    # Split at an intervening excursion outside the return origins' envelope,
    # with local volatility as slack; this catches long trend/round-trip gaps.
    while len(events)>=2:
        origins=[float(frame.Close.iloc[e['origin_idx']]) for e in events]
        cuts=[]
        for k in range(1,len(events)):
            # The next approach's extreme cannot justify the excursion that
            # preceded it; otherwise a large round trip validates itself.
            reference=origins[:k]+origins[k+1:]
            if phase:
                current_origins = [value for j, value in enumerate(origins)
                                   if j != k and events[j]['touch_idx'] >= start]
                if current_origins:
                    reference = current_origins
            boundary=min(reference) if side=='resistance' else max(reference)
            a,b=events[k-1]['touch_idx'],events[k]['touch_idx']
            path=frame.Close.iloc[a:b+1]
            slack=float(np.nanmedian(atr[a:b+1]))
            if phase:
                slack=max(slack, seed.range_high-seed.range_low)
            if not np.isfinite(slack):continue
            broken=(float(path.min())<boundary-slack if side=='resistance'
                    else float(path.max())>boundary+slack)
            inner_pivots, inner_atr = inner_swing_data or (pivots, atr)
            inner_cycles = (_separate_inner_range(frame, inner_pivots, inner_atr, a, b,
                                                   boundary, side) if phase else [])
            if broken or inner_cycles:cuts.append(k)
        if not cuts:break
        events=events[cuts[-1]:]
    if len(events)<2 or not any(e['touch_idx']>=start for e in events):return None
    first=events[0]
    if first['touch_idx']>=start and not (phase and reset > start):return None
    beginning=first['origin_idx']
    # Include an immediately preceding base at the same volatility scale, not
    # a fixed number of bars. Stop at the first different price regime.
    j=first['pivot_position']-1
    while j>=2:
        prior=pivots[j-2][0]
        if prior<reset:break
        scale=float(np.nanmedian(atr[prior:beginning+1]))
        if not np.isfinite(scale) or scale<=0 or abs(frame.Close.iloc[prior]-frame.Close.iloc[beginning])>scale:break
        beginning=prior;j-=2
    # The approach to the FIRST test may be a long one-way trend, not the
    # subsequent repeated range. Use later return origins to identify entry
    # into that range; do not count the entire initial rally/drop as DL.
    later=[float(frame.Close.iloc[e['origin_idx']]) for e in events[1:]]
    baseline=min(later) if side=='resistance' else max(later)
    first_origin=first['origin_idx'];touch=first['touch_idx']
    approach=frame.Close.iloc[beginning:touch+1].to_numpy()
    noise=atr[beginning:touch+1]
    outside=(approach<baseline-noise if side=='resistance' else approach>baseline+noise)
    incompatible=(float(frame.Close.iloc[first_origin])<baseline-atr[first_origin]
                  if side=='resistance' else float(frame.Close.iloc[first_origin])>baseline+atr[first_origin])
    if incompatible and np.any(outside):
        beginning=max(beginning,beginning+int(np.flatnonzero(outside)[-1])+1)
        intermediate = [p for p in pivots if first_origin < p[0] < touch]
        if phase and len(intermediate) < 2:
            # The first approach is a run INTO the range, not accumulation.
            # Start at its observed first contact rather than a % of that run.
            beginning = first['touch_idx']
    if beginning>=start and not (phase and reset > start):return None
    return dict(start_idx=beginning,scale=factor,side=side,reset_idx=reset,
                event_indices=[e['touch_idx'] for e in events],events=events,
                reset_policy='confirmed-phase' if phase else 'body',
                phase_resets=resets, search_band=[low, high])


def recover_price_cycles(frame, seed, *, market, direction, config):
    """Extend only when completed earlier returns agree across swing scales."""
    if not seed or seed.kline_count<10:return seed
    # No later observations than the candidate's original right boundary.
    visible=frame.iloc[:seed.structure_end_idx+1]
    platform=analyze_platform(visible,seed,config,market=market,entry_direction='auto',
                              boundary_search=True)
    sides=({'long':['resistance'],'short':['support']}.get(direction,
            ['resistance','support']))
    swings = {factor: confirmed_swings(visible, factor) for factor in SCALES}
    def proposals_for(candidate_platform, side, anchor=None, *, phase=False):
        phase_floor = None
        if phase:
            low, high = (getattr(candidate_platform, side+'_zone_'+key)
                         for key in ('low', 'high'))
            phase_floor = max((_phase_reset(visible, seed, pivots, atr,
                                            low, high, side)
                               for pivots, atr in swings.values()),
                              key=lambda item: item[0])
        # A coarse swing can hide a completed intervening phase that a finer
        # scale confirmed. Every candidate must respect the latest confirmed
        # separation, rather than voting that evidence away with coarser data.
        proposals = [p for factor in SCALES
                     if (p := _cycle_proposal(visible, seed, candidate_platform,
                                              side, factor, phase=phase,
                                              swing_data=swings[factor],
                                              phase_floor=phase_floor if phase else None,
                                              inner_swing_data=swings[SCALES[0]]))]
        if len(proposals) < 2 and not (
                phase and len(proposals) == 1 and len(proposals[0]['events']) >= 3):
            return None
        proposed = sorted(p['start_idx'] for p in proposals)[len(proposals)//2]
        if phase:
            price = getattr(candidate_platform, side+'_price')
            spread = max(abs(edge-price) for p in proposals for edge in p['search_band'])
            anchor = (float(price), len(proposals), spread)
        return (min(len(p['events']) for p in proposals), side, proposed, proposals, anchor)

    # Keep geometry and PT quality separate: first retain any already supported
    # conservative range, including its alternative level, before relaxing the
    # single-body reset. A newly popular support must not hide that resistance.
    strict = []
    alternatives = []
    segment = visible.iloc[seed.structure_start_idx:]
    local_atr = float(calc_atr(segment).mean())
    if np.isfinite(local_atr) and local_atr > 0:
        from copy import deepcopy
        middle = float(segment.Close.median())
        for price, freq in platform.all_candidates:
            for side in sides:
                if ((side == 'resistance' and price < middle)
                        or (side == 'support' and price > middle)):
                    continue
                level = _find_best_candidate(segment, [(price, freq)], side,
                    local_atr*config.pt_touch_tolerance_atr_ratio,
                    config.pt_min_touch_interval, local_atr, config,
                    zone_padding_body=float((segment.Close-segment.Open).abs().mean()))
                if level is None:
                    continue
                candidate = deepcopy(platform)
                for key in ('price', 'zone_low', 'zone_high'):
                    setattr(candidate, side+'_'+key, level[key])
                anchor = (float(price), int(freq), max(float(price)-level['zone_low'],
                                                       level['zone_high']-float(price)))
                alternatives.append((candidate, side, anchor, freq))
    for side in sides:
        proposal = proposals_for(platform, side)
        if proposal is not None:
            strict.append(proposal)
    if not strict:
        strict = [p for candidate, side, anchor, _ in alternatives
                  if (p := proposals_for(candidate, side, anchor)) is not None]

    def select(candidates):
        if all(c[4] is not None for c in candidates):
            return max(candidates, key=lambda c: (
                -abs(float(visible.Close.iloc[-1])-c[4][0]), c[0], -c[2]))
        return max(candidates, key=lambda c: (c[0], -c[2]))

    if strict:
        selected = select(strict)
        _, side, strict_start, _, anchor = selected
        candidate = platform
        if anchor is not None:
            candidate = next(c for c, s, a, _ in alternatives if s == side and a == anchor)
        phase = proposals_for(candidate, side, anchor, phase=True)
        if phase is not None and phase[2] < strict_start:
            selected = phase
    else:
        phases = [p for side in sides
                  if (p := proposals_for(platform, side, phase=True)) is not None]
        if not phases:
            phases = [p for candidate, side, anchor, freq in alternatives
                      if freq >= 2 and (p := proposals_for(candidate, side, anchor, phase=True)) is not None]
        if not phases:
            return seed
        selected = select(phases)
    _, side, start, proposals, anchor = selected
    if start == seed.structure_start_idx or seed.structure_end_idx-start+1 < 10:
        return seed
    measured=measure_explicit_structure(frame,start,seed.structure_end_idx,config)
    measured.boundary_selection_policy=POLICY
    measured.boundary_evidence=dict(version=POLICY,seed_start_idx=seed.structure_start_idx,
        seed_end_idx=seed.structure_end_idx,selected_start_idx=start,side=side,
        proposals=proposals,minimum_bars_used_to_select=False,
        fixed_percent_used_to_extend=False,teacher_boundary_verified=False)
    if anchor is not None:
        # Search radii remain in proposals.search_band; candidate_levels
        # carries identity only and cannot be reused as final PT thickness.
        measured.boundary_evidence['candidate_levels']={side:list(anchor[:2])}
    measured.reasoning=[f'按已确认价格往返定位结构：{seed.kline_count}根→{measured.kline_count}根',
        f'区间价格: {measured.range_low:.2f} ~ {measured.range_high:.2f}，振幅 {measured.range_pct:.2f}%',
        f'候选内实测{measured.kline_count}根，按配置最低根数{config.dl_min_klines}评级']
    return measured
