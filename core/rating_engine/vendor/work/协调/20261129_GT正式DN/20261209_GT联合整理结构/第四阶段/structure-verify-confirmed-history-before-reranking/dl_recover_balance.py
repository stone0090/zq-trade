"""Recover a missed mature DL only with repeated circulation in one price region."""
from core.rating_engine.paths import VENDOR_WORK_ROOT
from contextvars import ContextVar
from functools import lru_cache
import inspect
import os
import runpy
from itertools import groupby
from pathlib import Path
from core.rating_engine.manifest import matches_source_sha
from statistics import median
from textwrap import dedent

from numpy import array_split, quantile


import numpy as np


def accepted_gap(bars, at, direction):
    """Return the gap evidence only when the old candle's new range was still traded."""
    if at<20 or at+6>=len(bars):
        return None
    sign=1 if direction=='long' else -1
    far,near=('High','Low') if sign>0 else ('Low','High')
    prior=bars[at-4:at]
    launch=bars[at]
    typical=median(bar['High']-bar['Low'] for bar in bars[at-20:at])
    if typical<=0:
        return None
    limit=max(sign*bar[far] for bar in prior)
    lower,upper=sign*launch[near],sign*launch[far]
    body=sign*(launch['Close']-launch['Open'])
    if lower-limit<0.25*typical or body<typical:
        return None
    following=bars[at+1:at+7]
    closes=[sign*bar['Close'] for bar in following]
    if (min(closes)<=limit or sum(lower<=price<=upper for price in closes)<5
            or sum(y<=x for x,y in zip(closes,closes[1:]))<2):
        return None
    return {'gap_k':at+1,'prior_zone_end_k':at,'prior_price_boundary':sign*limit,
            'gap_width':lower-limit,'typical_bar_range':typical,
            'gap_candle_range':sorted([sign*lower,sign*upper]),
            'traded_range_witness_k':[at+k+2 for k,price in enumerate(closes) if lower<=price<=upper],
            'confirmation_k':at+7}


def accepted_trading_after_gap(bars, start, side, *, confirming_bars=6):
    """Return evidence for a local gap followed by a narrow, on-level trading range."""
    if side not in ('long', 'short') or start < 20 or start + confirming_bars >= len(bars):
        return None
    direction = 1 if side == 'long' else -1
    far, near = ('High', 'Low') if direction == 1 else ('Low', 'High')
    prior = bars[start - 4:start]
    typical = median(bar['High'] - bar['Low'] for bar in bars[start - 20:start])
    if typical <= 0:
        return None
    launch = bars[start]
    old_edge = max(direction * bar[far] for bar in prior)
    new_near, new_far = direction * launch[near], direction * launch[far]
    body = direction * (launch['Close'] - launch['Open'])
    full_move = new_far - new_near
    if new_near - old_edge < 0.25 * typical or body < typical:
        return None

    # Measure the band of actual closing prices. Slightly missing the first
    # candle's boundary is common, but closing back in the old region is not acceptance.
    closes = [direction * bar['Close'] for bar in bars[start + 1:start + 1 + confirming_bars]]
    low, high = min(closes), max(closes)
    tolerance = 0.25 * typical
    if (low <= old_edge or low < new_near - tolerance or high > new_far + tolerance
            or high - low > 0.5 * full_move):
        return None
    return {'gap_k': start + 1, 'prior_price_boundary': direction * old_edge,
            'gap_range': sorted((direction * new_near, direction * new_far)),
            'closed_acceptance_range': sorted((direction * low, direction * high)),
            'relative_closing_range': (high - low) / full_move,
            'tolerance': tolerance, 'confirmation_k': start + 1 + confirming_bars}


def continued_departure_after_accepted_gap(bars, at, side):
    """Prove an accepted intervening range before a later confirmed departure."""
    if at < 29 or at + 3 >= len(bars) or side not in ('long', 'short'):
        return None
    sign = 1 if side == 'long' else -1
    current = bars[at]
    if sign * (current['Close'] - current['Open']) <= 0:
        return None
    for earlier in range(at - 6, at - 10, -1):
        count = at - earlier - 1
        confirmed = accepted_trading_after_gap(bars, earlier, side, confirming_bars=count)
        if confirmed is None:
            continue
        extreme = max(sign * price for price in confirmed['gap_range'])
        close = sign * current['Close']
        if close <= extreme + confirmed['tolerance']:
            continue
        dwell = [sign * bar['Close'] for bar in bars[earlier + 1:at]]
        following = [sign * bar['Close'] for bar in bars[at + 1:at + 4]]
        if max(dwell) > extreme + confirmed['tolerance'] or min(following) <= extreme:
            continue
        if max(following) - extreme < 4 * confirmed['tolerance']:
            continue
        return {**confirmed, 'confirmed_departure_k': at + 1,
                'departure_close': current['Close'], 'following': [sign*x for x in following]}
    return None


def recent_traced_local_move(bars, evaluation, side):
    """Return a measured former level and its preserved displacement, if present."""
    if evaluation < 22 or side not in ('short', 'long'):
        return None
    direction = 1 if side == 'long' else -1
    edge_field = 'High' if direction == 1 else 'Low'

    for action in range(evaluation, evaluation - 3, -1):
        recent = bars[action - 8:action]
        typical = median(row['High'] - row['Low'] for row in bars[action - 20:action])
        if typical <= 0:
            continue
        boundary = max(direction * row[edge_field] for row in recent)
        event = bars[action]
        opened, closed = direction * event['Open'], direction * event['Close']
        intact_closes = [direction * bar['Close'] for bar in bars[action:evaluation + 1]]
        if (closed - opened < 1.5 * typical or opened > boundary
                or closed <= boundary or min(intact_closes) <= boundary):
            continue
        return {'move_k': action + 1, 'evaluation_k': evaluation + 1,
                'prior_outer_price': direction * boundary, 'body_in_median_ranges': (closed - opened) / typical,
                'closing_beyond_prior_edge': direction * closed}
    return None


def confirmed_swing_support_recovery(bars, side):
    from pandas import DataFrame

    from core.analyzer.structure_cycles import confirmed_swings

    if side not in ('long','short') or len(bars) < 100:
        return None
    size = len(bars)
    current = size - 1
    direction = 1 if side == 'long' else -1
    advancing, retreating = ('high','low') if direction == 1 else ('low','high')
    outer, inner = ('High','Low') if direction == 1 else ('Low','High')
    unit = median(item['High'] - item['Low'] for item in bars[-25:-1])
    if unit <= 0:
        return None

    frame = DataFrame(bars)
    coarse = []
    for scale in (2.0,2.5):
        shapes, _ = confirmed_swings(frame, scale)
        peaks = [(k,seen) for k, role,seen in shapes if role == advancing and size - 88 <= k < seen <= current][-2:]
        if len(peaks) != 2:
            return None
        first, second = (pair[0] for pair in peaks)
        if not 12 <= second - first <= 64:
            return None
        if direction * (bars[second][outer] - bars[first][outer]) < 0.8 * unit:
            return None
        central = next(((k,seen) for k,role,seen in reversed(shapes)
                        if role==retreating and first < k < seen < second),None)
        if central is None:
            return None
        coarse.append((first,central[0],second))
    if coarse[0] != coarse[1]:
        return None

    first, central, second = coarse[0]
    fine, _ = confirmed_swings(frame, 1.5)
    latest = next(((k,seen) for k,role,seen in reversed(fine)
                   if role==retreating and k > second and 1 <= current - k <= 10 and k < seen <= current),None)
    if latest is None:
        return None
    trough, confirmed = latest
    protected = direction * bars[central][inner]
    held = min(direction * row[inner] for row in bars[second+1:])
    recovered = direction * (bars[current]['Close'] - bars[trough][inner])
    if held < protected or recovered < 1.5 * unit:
        return None
    return {'side':side,'confirmed_scales':[2.0,2.5],'major_pivots_k':[first+1,central+1,second+1],
            'protected_price':direction * protected,'latest_turn_k':trough+1,
            'turn_confirmed_at_k':confirmed+1,'recovery_in_ranges':recovered/unit}


def completed_detour(bars, at, end):
    """A real detour has settled outside the old range before it returns."""
    for departure in range(max(64,at-90),at-9):
        prior = bars[departure-64:departure]
        unit = median(bar['High']-bar['Low'] for bar in prior[-24:])
        if unit <= 0:
            continue
        for sign,far,near in ((1,'High','Low'),(-1,'Low','High')):
            edge = max(sign*bar['Close'] for bar in prior)
            current = bars[departure]
            body = sign*(current['Close']-current['Open'])
            whole_gap = sign*current[near] > max(sign*bar[far] for bar in prior)
            if not whole_gap and body < 2.5*unit:
                continue
            outside = next((index for index in range(departure, departure+3)
                            if sign*bars[index]['Close'] > edge), None)
            if outside is None or any(sign*bar['Close'] <= edge for bar in bars[outside:outside+6]):
                continue
            for back in range(outside+6,end-1):
                if sign*bars[back][far] >= min(sign*bar[near] for bar in bars[back-6:back]):
                    if sign*bars[back]['Close'] <= edge:
                        break
                    continue
                if max(sign*bar['Close'] for bar in bars[back:back+3]) >= edge:
                    continue
                if any(sign*bar['Close'] >= edge for bar in bars[back+3:end+1]):
                    continue
                return {'outward_direction':'long' if sign>0 else 'short',
                        'departure':departure, 'return':back, 'old_outer_close':sign*edge,
                        'body_in_typical_ranges':body/unit,
                        'whole_gap_departure':whole_gap,
                        'outside_settlement':[outside,outside+5]}
    return None


def confirmed_redeparted_price_layer(bars, at, side, end):
    if not 90 <= at < len(bars) or not 0 <= end < at or side not in ('long','short'):
        return None
    proof=completed_detour(bars,at,end)
    if proof is None or proof['outward_direction']!=side:
        return None
    entered=proof['return']
    if not 0 < entered <= end or end-entered+1 >= 90:
        return None
    sign=1 if side=='long' else -1
    previous=bars[proof['outside_settlement'][0]:entered]
    edge=max(sign*row['Close'] for row in previous)
    unit=median(row['High']-row['Low'] for row in bars[at-24:at])
    launch=bars[at]
    if unit <= 0 or sign*(launch['Close']-launch['Open']) < .6*unit:
        return None
    if sign*launch['Close'] < edge - .25*unit or sign*launch['Close'] <= sign*proof['old_outer_close']:
        return None
    return {'start':entered,'end':end,'source':'换价后曾回到旧区，再次越入前一外侧成交区',
            'prior_excursion_outer_close':sign*edge,'new_evaluation_close':launch['Close'],
            'former_departure':proof,'bars_since_return':end-entered+1}


def combined_runs(ranked):
    runs=[]
    for start,end,score in sorted(ranked):
        if score <= .5:
            continue
        if runs and start<=runs[-1][1]:
            runs[-1][1]=max(end,runs[-1][1])
        else:
            runs.append([start,end])
    return runs


def mixed_failed_attempts(bars,prediction,platform,parent,launch,ranked):
    """Require a rejected old probe and separate contained in-parent attempts."""
    if not platform or not parent or type(launch) is not int:
        return None
    start,end,low,high=platform
    at=prediction['bar']
    if not (start==parent[0] and 0<=start<end<launch<=at<len(bars)
            and end-start+1>=90 and at<launch+3):
        return None
    side=prediction['direction']
    sign=1 if side=='long' else -1
    inner,outer=(low,high) if sign>0 else (-high,-low)
    c=[sign*b['Close'] for b in bars[:at+1]]
    openings=[sign*b['Open'] for b in bars[:at+1]]
    if not any(openings[k]<=outer<c[k] for k in range(launch,at+1)):
        return None
    ranked_groups=combined_runs(ranked)
    if not ranked_groups or any(right>=launch for _,right in ranked_groups):
        return None

    prior=[pair for pair in ranked_groups if pair[0]<start and pair[1]>=start]
    local=[pair for pair in ranked_groups if pair[0]>=start]
    if len(prior)!=1 or not local:
        return None
    external=[k for k in range(start,prior[0][1]+1) if c[k]>outer]
    if len(external)!=1:
        return None
    spike=external[0]
    if not spike+1<local[0][0] or c[spike+1]>=inner:
        return None
    # Independent prior breaks protect 2nd. The intervening history may
    # revisit the level, but it must never hold consecutive outside closes.
    if any(c[k]>outer and c[k+1]>outer for k in range(start,launch-1)):
        return None
    for left,right in local:
        former=c[spike+1:left]
        if not former or max(c[left:right+1])>min(outer,max(former)):
            return None
        if not right+1<launch or min(c[right+1:launch])>=inner:
            return None
    return {'platform':list(platform),'probe':spike,'return':spike+1,'local_intervals':local,'launch':launch}


def confirmed_rising_crest_then_reset(bars, at, direction, end):
    if at < 145 or at >= len(bars) or not 0 <= end < at or direction not in ('long','short'):
        return None
    # Make the old advance positive, regardless of the direction of today's move.
    sign = 1 if direction=='short' else -1
    crest_role, pullback_role = ('high','low') if sign == 1 else ('low','high')
    crest_field, floor_field = ('High','Low') if sign == 1 else ('Low','High')
    median_range = median(row['High'] - row['Low'] for row in bars[at-24:at])
    if median_range <= 0:
        return None
    move=bars[at]
    if sign*(move['Open']-move['Close']) < 3*median_range:
        return None
    floor = min(sign*row[floor_field] for row in bars[at-30:at])
    if sign*move[crest_field] > floor or sign*move['Open'] >= floor:
        return None

    from pandas import DataFrame
    from core.analyzer.structure_cycles import confirmed_swings

    frame=DataFrame(bars[:at+1])
    confirmed=[]
    for scale in (2.0,2.5):
        swings,_=confirmed_swings(frame,scale)
        highs=[k for k,role,seen in swings if role==crest_role and at-89 <= k <= seen <= end]
        if len(highs)<3:
            return None
        crest,later,next_later=highs[-3:]
        if end-crest+1>=90 or at-crest<50 or crest<54:
            return None
        peak,following,nearest=(sign*bars[k][crest_field] for k in highs[-3:])
        if min(peak-following,following-nearest)<median_range:
            return None
        earlier=max(sign*row[crest_field] for row in bars[crest-54:crest-14])
        if peak-earlier<1.5*median_range:
            return None
        kept=[k for k in range(crest,crest+8) if sign*bars[k]['Close']>earlier]
        if len(kept)<6:
            return None
        lows=[k for k,role,seen in swings
              if role==pullback_role and crest<k<=seen<=end]
        if len(lows)<2:
            return None
        prior,latest=lows[-2:]
        if sign*(bars[prior][floor_field]-bars[latest][floor_field])<median_range:
            return None
        confirmed.append((crest,later,next_later,prior,latest))
    if confirmed[0]!=confirmed[1]:
        return None
    crest,later,next_later,prior,latest=confirmed[0]
    return {'start':crest,'end':end,'source':'旧价区上移后的大摆动反向跌破，原段未重新形成足长整理',
            'former_crest_k':crest+1,'later_crest_ks':[later+1,next_later+1],
            'lower_turn_ks':[prior+1,latest+1],'current_outer_edge':sign*floor,
            'confirmed_scales':[2.0,2.5],'bars_after_crest':end-crest+1}


def edge_rotation(market, at, side):
    from pandas import DataFrame
    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.types import AnalyzerConfig

    bars = market['bars'][:at + 1]
    minimum = AnalyzerConfig().dl_min_klines
    if at < minimum:
        return []
    sign = 1 if side == 'long' else -1
    high, low = ('High', 'Low') if sign == 1 else ('Low', 'High')
    top, bottom = ('high', 'low') if sign == 1 else ('low', 'high')
    cross = bars[at]
    if sign * (cross['Close'] - cross['Open']) <= 0:
        return []
    frame = DataFrame(bars[:at])
    swings = [confirmed_swings(frame, scale)[0] for scale in SCALES]
    pivots = [{(point, role): seen for point, role, seen in layer} for layer in swings]
    shared = set.intersection(*(set(layer) for layer in pivots))
    ordered = [(point, role, max(layer[point, role] for layer in pivots)) for point, role in sorted(shared)]
    proof = []
    for (origin, one, seen_origin), (peak, two, seen_peak), (retreat, three, seen_retreat) in zip(
        ordered, ordered[1:], ordered[2:]
    ):
        if (one, two, three) != (bottom, top, bottom) or at - origin < minimum:
            continue
        if seen_origin >= peak or seen_peak >= retreat:
            continue
        # Compare the traded edge of the same first directional peak. A
        # later high reached once while approaching the launch is enough for
        # DL evidence, without counting it as a completed PT retest.
        edge_bar = max(range(peak, min(seen_peak, retreat)), key=lambda k: sign * bars[k][high])
        edge = sign * bars[edge_bar][high]
        peak_body = sign * bars[peak]['Close']
        noise = median(bar['High'] - bar['Low'] for bar in bars[peak:seen_peak + 1])
        if noise <= 0:
            continue
        inner = max(peak_body, edge - noise)
        if not inner - noise <= sign * cross['Open'] <= edge < sign * cross['Close']:
            continue
        floor = sign * bars[origin][low]
        if sign * bars[retreat]['Close'] <= floor or inner - sign * bars[retreat]['Close'] <= noise:
            continue
        accepted = []
        broken = False
        for k in range(peak + 1, at):
            candle = bars[k]
            near, far, price = (sign * candle[field] for field in (low, high, 'Close'))
            if price > edge or price < floor:
                broken = True
                break
            if k >= seen_retreat and near <= edge and far >= inner and price >= inner:
                accepted.append(k)
        if broken or not accepted:
            continue
        if not any(sign * bars[k]['Close'] < inner for k in range(accepted[0] + 1, at)):
            continue
        proof.append({
            'parent': [origin + 1, at],
            'first_peak': peak + 1, 'first_peak_confirmed': seen_peak + 1,
            'natural_retreat': retreat + 1, 'retreat_confirmed': seen_retreat + 1,
            'return_visits': [k + 1 for k in accepted], 'launch': at + 1,
            'price_band': sorted((sign * inner, sign * edge)), 'origin_floor': sign * floor,
            'retreat_close': bars[retreat]['Close'], 'bar_range_reference': noise,
            'latest_close': cross['Close'], 'latest_open': cross['Open'],
        })
    return proof


def verify_recovered_edge_platform(market, result, worker, proof):
    from core.gt_platform_evidence import band_candidates, group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.types import AnalyzerConfig
    from v3_entry_events import gated

    prediction = result['prediction']
    grades = prediction['grades']
    if grades['pt'] not in {'S', 'A', 'B'} or prediction['group'] != '近两周没机会':
        return result
    at, side = prediction['bar'], prediction['direction']
    start, end = proof['parent']
    tail = result['ty_observation']
    launch = tail['launch'] if tail['launch'] is not None else at
    if not start <= end < at or launch <= start:
        return result
    end = min(end, launch - 1)
    context, spans, _, price = worker.ty.engine.observations(market, at, side)
    if worker.deps.digest(context.dataset) != prediction['entry_sha']:
        raise ValueError('补回整理段的平台复核读取了其他评估点')
    selected = price.facts.get('selected_band')
    parent = spans.get('selected_structure')
    if not parent or parent[0] != start or not selected and 'occupation' not in proof:
        return result
    selected = tuple(selected) if selected else None
    bands = {selected} if selected else set()
    edge_rotation = proof.get('old_edge_rotation')
    if edge_rotation is not None:
        bands.add(tuple(edge_rotation['price_band']))
    bars = market['bars'][:at + 1]
    bands.update(level for level, _ in band_candidates(bars, start, end, side, market['market']))
    basis = result.get('basis') or {}
    mark = basis.get('pt_mark')
    if mark:
        if mark[0] != start:
            return result
        bands.add(tuple(mark[2:]))
    minimum = AnalyzerConfig().pt_min_touch_count
    outcomes = []
    for band in sorted(bands):
        reset, contacts = active_phase(contact_roles(bars, band, start, end, side))
        visits = [visit['span'] for visit in contacts]
        groups = [[visits[0]]] if visits else []
        uncertain = 0
        for prior, following in zip(visits, visits[1:]):
            pair, _ = group_retests(bars, [prior, following], end, side, band=band)
            if pair is None:
                uncertain += 1
                groups[-1].append(following)
            elif len(pair) == 2:
                groups.append([following])
            else:
                groups[-1].append(following)
        maximum = len(groups) + uncertain
        if maximum >= minimum or (reset and maximum >= 2):
            return result
        outcomes.append({'band': band, 'rounds': groups, 'uncertain_separators': uncertain})

    if not outcomes:
        return result
    if selected is None:
        measured = max(outcomes,key=lambda item: (
            len(item['rounds']), -abs(sum(item['band'])/2-bars[at]['Close'])))
    else:
        measured = next(item for item in outcomes if item['band'] == selected)
    selected,rounds = measured['band'],measured['rounds']
    eligible = gated({**grades, 'pt': 'C'})
    keys = ('bar', 'direction', 'entry_sha')
    coordinate = {key: prediction[key] for key in keys}
    changed = list(dict.fromkeys((*basis.get('changed_dimensions', ()),
                                 *(key for key in grades if eligible[key] != grades[key]))))
    count = len(rounds)
    line = f'补回的整理段内，实际价带在启动前仅确认 {count} 轮独立试价，同段候选也未证实三轮。'
    return {**result,
            'prediction': {**prediction, 'grades': eligible},
            'sf_observation': {**coordinate, 'sf': eligible['sf']},
            'ty_observation': {**coordinate, 'ty': eligible['ty'], 'span': None, 'launch': None},
            'ty_reason': None, 'dn_reason': None,
            'pt_rounds': [[group[0][0], group[-1][1]] for group in rounds],
            'pt_window': [start, end],
            'recovered_edge_platform_evidence': outcomes,
            'basis': {**basis, 'changed_dimensions': changed,
                      'pt_mark': [start, end, *selected], 'pt_line': line}}


def matrix(chart, *, extended=True):
    from scripts.v3_benchmark.v3_event_locator import proposals

    coords, original = proposals(chart)
    if not extended:
        return [tuple(v[:2]) for v in coords], original

    bars = chart['bars']
    opened, high, low, close = (np.asarray([row[key] for row in bars])
                                for key in ('Open','High','Low','Close'))
    ranges = high - low
    end = len(bars) - 1
    extras = []
    for at, side, edge, width in coords:
        sign = 1 if side == 'long' else -1
        unit = max(float(np.median(ranges[at-24:at])), 1e-8)
        prices = sign * close
        highs = high if sign == 1 else -low
        current = prices[at]
        after = prices[at:min(at+10,end)+1]
        lead = (current - prices[at-1]) / unit
        body = (current - sign * opened[at]) / unit
        since = end-at
        features = [
            at==end, np.exp(-since/4), np.exp(-since/16), np.exp(-since/48),
            min(lead,0), min(body,0), max(lead,0), max(body,0),
            (np.median(after)-current)/unit, (min(after)-current)/unit,
            (max(after)-current)/unit, (prices[-1]-current)/unit,
        ]
        for length in (8,24,64):
            section = prices[at-length:at]
            candidate_range = high[at-length:at] - low[at-length:at]
            first = np.median(section[:length//3])
            last = np.median(section[-(length//3):])
            high_edge = np.quantile(highs[at-length:at],.85)
            low_edge = np.quantile((low if sign == 1 else -high)[at-length:at],.15)
            envelope = max(high_edge-low_edge,unit)
            prior_peak = np.max(highs[at-length:at-2])
            revisit = highs[at-length:at] >= high_edge-unit*.25
            spaced = np.count_nonzero(revisit & ~np.r_[False,revisit[:-1]])
            features.extend([
                (current-high_edge)/envelope, (current-prior_peak)/unit,
                (current-first)/envelope, (last-first)/envelope,
                np.mean(np.diff(section)>0)-np.mean(np.diff(section)<0),
                float(np.median(candidate_range))/unit, spaced/np.sqrt(length),
            ])
        extras.append(features)
    if not extras:
        return [], original
    return [tuple(v[:2]) for v in coords], np.c_[original,np.asarray(extras)]


def logits(features, model):
    transformed = np.clip((features - model['center']) / model['scale'],-6,6)
    return transformed @ model['coefficients']


def distribution(features, model):
    score = logits(features,model)
    weights = np.exp(score-np.max(score))
    return weights/np.sum(weights)


def choose(chart, model, incumbent, qualified=False):
    coords, features = matrix(chart)
    return choose_from_matrix(coords,features,model,incumbent,qualified,len(chart['bars'])-1)


def choose_from_matrix(coords,features,model,incumbent,qualified,last):
    from math import log

    if incumbent not in coords:
        return incumbent, {'reason':'incumbent_outside_pool'}
    probabilities = distribution(features,model)
    terminal = max((i for i,p in enumerate(coords) if p[0]==last),
                   key=lambda i:probabilities[i])
    recent = [i for i,p in enumerate(coords) if p[0]==last]
    same_clock = [i for i,p in enumerate(coords) if p[0]==incumbent[0]]
    recent_mass = float(sum(probabilities[i] for i in recent))
    old = coords.index(incumbent)
    old_mass = float(sum(probabilities[i] for i in same_clock))
    relative = log(max(recent_mass,1e-12)/max(old_mass,1e-12))
    ranking = np.argsort(probabilities)[::-1]
    top = int(ranking[0])
    # Keep an independently qualified historical chain. Otherwise the same
    # model weighs the latest report against the existing observed point.
    if qualified and incumbent[0]!=last:
        winner = old
    elif incumbent[0]==last:
        winner = terminal if probabilities[terminal] >= probabilities[old]*1.4 else old
    elif top in recent and recent_mass>=.42 and relative>=.75:
        winner = terminal
    else:
        winner = old
    return coords[winner], {
        'incumbent':list(incumbent),'selected':list(coords[winner]),'model_top':list(coords[top]),
        'latest_mass':recent_mass,'incumbent_clock_mass':old_mass,
        'protected_by_prerequisites':qualified,'score_difference':relative,
    }
def retained_price_event(bars, incumbent):
    at, side = incumbent
    if at < 65:
        return None
    sign = 1 if side=='long' else -1
    unit = float(median(b['High']-b['Low'] for b in bars[at-20:at]))
    if unit <= 0:
        return None
    mark = bars[at]
    # Test that a substantive candle actually cleared a broad outer price
    # area visible before the selected bar. This guards the observed event
    # separately from DL qualification.
    extreme = [sign*b['High' if sign==1 else 'Low'] for b in bars[at-64:at]]
    boundary = float(np.quantile(extreme,.9))
    opening,closing = sign*mark['Open'],sign*mark['Close']
    if closing-opening<unit or closing<=boundary:
        return None
    return {'k':at+1,'direction':side,'prior_range_k':[at-63,at],
            'prior_outer_price':sign*boundary,'closing':mark['Close'],
            'distance_outside_ranges':(closing-boundary)/unit,
            'signed_body_ranges':(closing-opening)/unit}


RANK_PARAMETERS = {'center': [49.0, 0.0, 0.515282155160351, 0.5454545454545445, 0.0, 1.1093746274706149, -0.4194831013916471, -0.538382209536936, -0.08333333333333087, -0.18750000000000694, 0.6250000000000083, 0.0, 0.3294213741074674, -0.4210526315789469, 0.33807829181494664, 7.5787234042553395, 0.0, 4.785117392129009e-06, 0.04677062238395898, 0.3602945695614049, 0.0, 0.0, 0.5454545454545506, 0.5185153788553102, 0.0, -1.2941093501564342, 1.0, 0.0, -0.25330597293059626, -1.0628606928572393, 0.2525252525252517, -0.07362835857413214, 0.0, 1.0, 0.35355339059327373, -0.3553488372093006, -2.4444444444444433, 0.1196372577948264, -0.05337465564738325, 0.0, 1.0, 0.4082482904638631, -0.39999983846556053, -3.9400098419564893, 0.09708906996018896, -0.017124767814054687, 0.0, 1.0000000000000064, 0.5], 'scale': [29.48345365193164, 0.1540903152420067, 0.9203348103696884, 1.0285400831204983, 0.5900127696146892, 1.1375185347337011, 0.47924602796193405, 0.4505389463195775, 1.7423526412597856, 3.053958097775309, 1.7860702930820638, 1.036425658359315, 1.1808674073963787, 1.1788411289347427, 0.2744714243426468, 4.384640710150914, 0.1540903152420067, 0.19074906380220874, 0.25973775853355996, 0.2551602066361374, 0.3983958576991785, 0.3492345944629508, 0.9498839333200015, 0.8422780458132295, 1.8649470611112526, 2.0315937084260747, 2.101298123503885, 7.86089627072037, 0.6530629872916506, 2.2523772474815957, 0.7868925582981187, 0.5589897197134919, 0.3447055218134881, 0.23077408211454684, 0.20804150380220282, 0.5629801844102162, 2.9172587146204103, 0.6971319576041044, 0.49997085242902395, 0.18232954445804955, 0.1, 0.21169277584190482, 0.5612419932983771, 4.099783367664823, 0.7106792578743119, 0.4972039832099287, 0.11123078714254071, 0.13974358284943447, 0.2052168375513128], 'coefficients': [-0.3854521418517271, 0.2181770594066232, 0.23937643424124205, 0.003508796025554058, 0.10293728664171448, 0.1757665225923896, 0.06341516415451187, -0.0985327964244116, -0.06402302209311825, -0.22578713476482354, 0.23210263717383478, 0.2842314910646773, 0.33749021980450866, -0.07391287212742687, -0.15320281478690442, -0.45147102371680237, 0.2181770594066232, 0.2145545331769198, 0.292685468221621, 0.3750478453176533, -0.09476493859610335, -0.019244013066749187, -0.045357671372193396, 0.1608814155088399, 0.12587675243734436, 0.11422630910674586, 0.2921779336202565, 0.22304054004084561, 0.21634817458211164, 0.28007091560332886, 0.09078951931815363, -0.0986459022950071, -0.11345300450199693, 0.11086303450726535, 0.1294146594799346, 0.24973862364197993, 0.16514261029177474, 0.1548694481291934, -0.1724043235393113, -0.09067866500482501, 0.0, 0.3279552729812345, 0.09351738861740139, 0.23525102596894173, 0.11937686603347909, 0.1283450482071017, 0.051295421651708514, 0.02316026291149807, 0.2992766494759622], 'role_balanced': True, 'features': 'extended_geometry', 'training_count': 126, 'training_inputs_sha': 'ff3d54b2ab10de65f37d5d7c028243b2e6c6826cabb10bb277ba83e5e32bbb37'}

ENTRY = ('bar', 'direction', 'entry_sha')


def confirmed_repricing(bars, start, end):
    """Find a durable price gap into a region that lacked prior acceptance."""
    events = {}
    for i in range(max(24, start - 1), end - 10):
        left, right = bars[i-12:i], bars[i:i+12]
        older = bars[max(0,i-56):i]
        unit = median(b['High'] - b['Low'] for b in left)
        if unit <= 0:
            continue
        for sign, far, near in ((1, 'High', 'Low'), (-1, 'Low', 'High')):
            edge = max(sign*b[far] for b in left)
            new_low = sign*bars[i][near]
            if new_low - edge < 0.35 * unit:
                continue
            old_visits = [sign*b['Close'] >= new_low for b in older]
            old_runs = [sum(1 for _ in sequence) for reached, sequence in groupby(old_visits) if reached]
            # An earlier accepted visit means the gap can remain part of the
            # same existing box, even when it leaves the last few candles.
            if any(run >= 6 for run in old_runs):
                continue
            closes_outside = [i+j for j, b in enumerate(right) if sign*b['Close'] > edge]
            if len(closes_outside) >= 9:
                events[i] = {'gap_bar': i, 'older_edge': sign*edge, 'whole_bar_near': sign*new_low,
                             'closure_evidence': closes_outside, 'older_occupancy': old_runs}
    return events


def balance_evidence(bars, start, end, at, side, pivots, repricing=None):
    import numpy as np

    if not 0 <= start <= end < at < len(bars) or end-start+1 < 90:
        return None
    unit = median(b['High'] - b['Low'] for b in bars[max(start, end-35):end+1])
    if unit <= 0:
        return None
    sign = 1 if side == 'long' else -1
    close = np.array([b['Close'] * sign for b in bars[start:end+1]])
    intervals = [np.quantile(part, [0.25, 0.75]) for part in np.array_split(close, 3)]
    shared_low = max(float(pair[0]) for pair in intervals)
    shared_high = min(float(pair[1]) for pair in intervals)
    if shared_low >= shared_high:
        broad = [np.quantile(part, [0.1, 0.9]) for part in np.array_split(close, 3)]
        if not repricing or shared_low - shared_high > unit:
            return None
        shared_low = max(float(pair[0]) for pair in broad)
        shared_high = min(float(pair[1]) for pair in broad)
        if shared_low >= shared_high:
            return None
    center = float(np.median(close))
    points = [(k, 'high' if bars[k]['Close'] * sign > center else 'low')
              for k, _, confirmed in pivots
              if start <= k <= confirmed <= end and abs(bars[k]['Close'] * sign - center) >= unit]
    turns = [[left, right] for (left, near), (right, far) in zip(points, points[1:]) if near != far]
    required = 2 if repricing else 3
    if len(turns) < required or turns[0][0] > start + len(close) // 2:
        return None
    boundary = float(np.quantile(close, 0.9))
    terminal = bars[at]
    departure = sign * terminal['Close'] - boundary
    window = bars[start:end+1]
    full_range = max(b['High'] for b in window) - min(b['Low'] for b in window)
    departure_limit = max(4 * unit, full_range / 2) if repricing else 4 * unit
    if not 0 <= departure <= departure_limit:
        return None
    if abs(close[-1] - boundary) > (3 * unit if repricing else 1.5 * unit):
        return None
    # The last move may touch or cross the boundary but must start near the
    # region. A gap away from the region does not certify the whole earlier box.
    approaching = bars[end+1:at+1]
    gap_limit = departure_limit if repricing else 2 * unit
    if any(min(sign * b['Open'], sign * b['Close']) > boundary + gap_limit for b in approaching):
        return None
    return {'parent': [start, end], 'common_zone': sorted([sign*shared_low, sign*shared_high]),
            'median_bar_range': unit, 'rotation_ends': turns, 'departure_from_outer_close': departure,
            'outer_close': sign * boundary, 'repricing': repricing}


def contained_evidence(bars, start, end, at, pivots, reset):
    if not 0 <= start <= end < at < len(bars) or end-start+1 < 90:
        return None
    parent = bars[start:end+1]
    unit = median(b['High'] - b['Low'] for b in parent[-36:])
    if unit <= 0:
        return None

    closes = [row['Close'] for row in parent]
    thirds = array_split(closes, 3)
    center_low = max(quantile(part, .25) for part in thirds)
    center_high = min(quantile(part, .75) for part in thirds)
    low = max(quantile(part, .1) for part in thirds)
    high = min(quantile(part, .9) for part in thirds)
    if high - low < unit or center_low - center_high > (unit if reset else 0):
        return None

    relevant = [(k,'High' if role=='high' else 'Low')
                for k,role,confirmed in pivots if start <= k <= confirmed <= end]
    turns = [[a,b] for (a,va),(b,vb) in zip(relevant,relevant[1:])
             if va!=vb and b-a >= 5 and abs(bars[b][vb]-bars[a][va]) >= 2.5*unit]
    if len(turns) < 3:
        return None
    if turns[0][0] > start + len(parent)//3 or turns[-1][1] < start + len(parent)//2:
        return None

    # The release grade owns the directional crossing. DL only needs the
    # observed candle to remain related to the established price area.
    floor, roof = min(b['Low'] for b in parent), max(b['High'] for b in parent)
    opening, closing = bars[at]['Open'], bars[at]['Close']
    if not floor <= opening <= roof or not floor-3*unit <= closing <= roof+3*unit:
        return None
    return {'parent':[start,end], 'common_zone':[float(low),float(high)],
            'median_bar_range':unit,'rotation_ends':turns,'repricing':reset,
            'prior_area':[floor,roof],'current_candle':[opening,closing]}


def contained_parent(bars, at, spans, pivots, repricing):
    long_ends = {min(span[1],at-1) for span in spans.values()
                 if span is not None and span[1] - span[0] + 1 >= 90 and at - span[1] <= 4}
    for end in sorted(long_ends):
        long_starts = [span[0] for span in spans.values() if span is not None and min(span[1],at-1)==end
                       and end-span[0]+1>=90]
        earliest = max(0, max(end-169,min(long_starts)))
        # Only start at measured boundaries or at the left end of a
        # confirmed excursion. Never backdate past the active gap.
        starts = set(long_starts)
        starts.update(k for k,_,confirmed in pivots if earliest <= k <= end-89 and confirmed<=end)
        resets = repricing(bars,max(0,earliest-16),end)
        last_reset = max(resets,default=None)
        if last_reset is not None:
            # Do not start counting the new balance during initial price discovery.
            accepted = resets[last_reset]['closure_evidence'][8]
            earliest = max(earliest, accepted)
        for start in starts:
            if not earliest <= start <= end-89:
                continue
            reset = resets.get(last_reset) if last_reset is not None and start-last_reset<=20 else None
            if reset is None:
                continue
            evidence = contained_evidence(bars,start,end,at,pivots,reset)
            if evidence is not None:
                yield evidence


def discover_native_balance(market, prediction, spans):
    from pandas import DataFrame, DatetimeIndex
    from core.analyzer.structure import measure_explicit_structure
    from core.analyzer.structure_cycles import SCALES, confirmed_swings, recover_price_cycles
    from core.types import AnalyzerConfig

    at, side = prediction['bar'], prediction['direction']
    if at < 90:
        return None
    bars = market['bars']
    config = AnalyzerConfig()
    frame = DataFrame(bars[:at])
    frame.index = DatetimeIndex(frame['time'])
    pivots, _ = confirmed_swings(frame, SCALES[-1])
    windows = set()
    for name in ('selected_structure', 'balance_envelope_32', 'balance_envelope_64', 'balance_envelope_96'):
        span = spans.get(name)
        if not span:
            continue
        left, right = span
        end = min(right, at-1)
        if not 0 <= left < end:
            continue
        windows.add((left, end))
        seed = measure_explicit_structure(frame, left, end, config)
        recovered = recover_price_cycles(frame, seed, market=market['market'], direction=side, config=config)
        windows.add((recovered.structure_start_idx, min(recovered.structure_end_idx, at-1)))

    supported = {}
    for start, end in windows:
        shifts = confirmed_repricing(bars, start, end)
        newest = max(shifts, default=None)
        if newest is not None:
            start = max(start, newest + 1)
        supported[start, end] = shifts.get(newest)

    for (start, end), event in sorted(supported.items(), reverse=True):
        proof = balance_evidence(bars, start, end, at, side, pivots, event)
        if proof is not None:
            return {**proof, 'nominations': [list(value) for value in sorted(supported)]}

    contained = list(contained_parent(bars, at, spans, pivots, confirmed_repricing))
    if not contained:
        return None
    # Prefer the latest, independently supported start to avoid counting older structure.
    chosen = max(contained, key=lambda evidence: tuple(evidence['parent']))
    return {**chosen, 'method': 'contained_price_rotation',
            'nominations': sorted({tuple(evidence['parent']) for evidence in contained})}


def displacement_repricing(bars,start,end):
    events={}
    for at in range(max(24,start-1),end-11):
        comparison=bars[at-12:at]
        unit=median(bar['High']-bar['Low'] for bar in comparison)
        if unit<=0:
            continue
        before=bars[max(0,at-56):at]
        after=bars[at+1:at+13]
        event=bars[at]
        for sign,far,near in ((1,'High','Low'),(-1,'Low','High')):
            edge=max(sign*bar[far] for bar in comparison)
            opening=sign*event['Open']
            closed=sign*event['Close']
            reached=sign*event[near]
            if reached>edge or closed-max(opening,edge)<3*unit:
                continue
            accepted_edge=closed-unit
            prior=[sign*bar['Close']>=accepted_edge for bar in before]
            occupancy=[sum(1 for _ in run) for beyond,run in groupby(prior) if beyond]
            if max(occupancy,default=0)>=6:
                continue
            whole=[at+i+1 for i,bar in enumerate(after) if sign*bar[near]>edge+unit]
            actual_close=[at+i+1 for i,bar in enumerate(after) if sign*bar['Close']>edge]
            if len(whole)<9 or whole[0]>at+2:
                continue
            events[at]={'kind':'settled_directional_displacement','gap_bar':at,'older_edge':sign*edge,
                        'whole_bar_near':event[near],'closure_evidence':actual_close,
                        'older_occupancy':occupancy,'outside_entire_bars':whole,
                        'median_bar_range':unit}
    return events


def discover_balance(market, prediction, spans):
    original = discover_native_balance(market, prediction, spans)
    if original is not None:
        return original

    from pandas import DataFrame
    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    at, side = prediction['bar'], prediction['direction']
    bars = market['bars']
    names = ('selected_structure', 'balance_envelope_32', 'balance_envelope_64', 'balance_envelope_96')
    windows = set()
    for name in names:
        if not (span := spans.get(name)):
            continue
        left, end = span
        right = min(end, at-1)
        if right-left+1 >= 90 and at-right <= 4:
            windows.add((left, right))
    if not windows:
        return None
    before = min(left for left, _ in windows)
    last = max(right for _, right in windows)
    events = displacement_repricing(bars, before, last)
    if not events:
        return None
    day = max(events)
    already_recognized = confirmed_repricing(bars, before, last)
    if day <= max(already_recognized, default=-1):
        return None
    event = events[day]

    frame = DataFrame(bars[:at])
    pivots, _ = confirmed_swings(frame, SCALES[-1])
    cross_scale, _ = confirmed_swings(frame, SCALES[-2])
    trusted = {(index, kind) for index, kind, _ in cross_scale}
    continuous = event['outside_entire_bars']
    accepted = continuous[8]
    retracement = 'low' if bars[day]['Close'] > bars[day]['Open'] else 'high'
    origins = [(k, when) for k, kind, when in pivots
               if kind == retracement and k in continuous and k <= accepted <= when
               and (k, kind) in trusted]
    if not origins:
        return None
    origin, confirmed = origins[-1]

    proofs = []
    for left, right in windows:
        if left > origin or right-origin+1 < 90 or confirmed > right:
            continue
        evidence = balance_evidence(bars, origin, right, at, side, pivots, event)
        if evidence is not None:
            proofs.append({**evidence, 'acceptance_bar': accepted,
                           'origin_confirmation_bar': confirmed,
                           'rule': 'accepted_body_price_layer_confirmed_origin'})
    if not proofs:
        return None
    return max(proofs, key=lambda proof: tuple(proof['parent']))


def grounded_native_balance(market, prediction, spans):
    """Verify recovery candidates against a traded interval and causal origin."""
    from pandas import DataFrame
    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    proof = discover_balance(market, prediction, spans)
    if proof is None:
        return None
    first, last = proof['parent']
    at, side = prediction['bar'], prediction['direction']
    bars = market['bars']
    frame = DataFrame(bars[:at])
    coarse, fine = (confirmed_swings(frame,scale)[0] for scale in reversed(SCALES[-2:]))
    event = proof['repricing']

    if event is None:
        low, high = proof['common_zone']
        # A sliver shared by the three closing-price distributions can be
        # caused by passing across a level during separate price moves.
        if high-low < proof['median_bar_range'] or not contained_evidence(bars,first,last,at,fine,None):
            return None
        return proof

    accepted = proof.get('acceptance_bar',event['closure_evidence'][8])
    confirmed_fine = {(i,kind) for i,kind,when in fine if when<=last}
    origin = next((i for i,kind,when in coarse if accepted<=i<=when<=last and (i,kind) in confirmed_fine),None)
    if origin is None:
        return None
    first = max(first,origin)
    if last-first+1 < 90:
        return None
    if first == proof['parent'][0]:
        return proof
    scoped = balance_evidence(bars,first,last,at,side,coarse,event)
    if scoped is None or not contained_evidence(bars,first,last,at,fine,event):
        return None
    return {**proof,**scoped,'confirmed_origin':origin,'acceptance_bar':accepted}


def current_pressure(bars):
    """Combine close location and sustained movement on the completed prefix."""
    close = bars[-1]['Close']
    scores = {}
    for size in (8, 24, 72):
        window = bars[-size:]
        lo = min(bar['Low'] for bar in window)
        hi = max(bar['High'] for bar in window)
        span = hi - lo
        if span == 0:
            scores[size] = 0.0
            continue
        front = median(bar['Close'] for bar in window[:size // 3])
        back = median(bar['Close'] for bar in window[-(size // 3):])
        scores[size] = 0.5 * ((2 * close - hi - lo) / span + (back - front) / span)
    pressure = (scores[8] + 2 * scores[24] + 2 * scores[72]) / 5
    return pressure, scores


def reclaim_direction(bars):
    from pandas import DataFrame
    from core.analyzer.structure_cycles import confirmed_swings

    end = len(bars) - 1
    if end < 97:
        return None
    closes = [bar['Close'] for bar in bars]
    pivots, _ = confirmed_swings(DataFrame(bars), 1.5)
    candidates = []
    for prior, current in zip(pivots, pivots[1:]):
        old_bar, old_role, _ = prior
        turn, role, confirmed = current
        if turn < end - 32 or old_bar < turn - 28 or old_role == role:
            continue
        sign = 1 if role == 'low' else -1
        unit = median(bar['High'] - bar['Low'] for bar in bars[turn-12:turn+1])
        if unit <= 0:
            continue
        edge = sign*closes[old_bar]
        after = [sign*value for value in closes[confirmed:]]
        crossings = [confirmed+i for i in range(len(after)-2)
                     if min(after[i:i+3]) > edge + 0.2 * unit]
        if not crossings:
            continue
        first = crossings[0]
        if first < end - 14 or min(after[-3:]) < edge - 0.25 * unit:
            continue
        start = first-confirmed
        if any(value < edge - unit for value in after[start+3:]):
            continue
        if edge - sign*closes[turn] < 2 * unit:
            continue
        candidates.append({'side':'long' if sign==1 else 'short',
                           'turn':turn, 'barrier_k':old_bar, 'barrier':closes[old_bar],
                           'first_confirmed_closes': [first, first+2], 'unit':unit})
    return candidates[-1] if candidates else None


def reclaim_qualified_historical_band(bars, prior, mark, observed):
    """Confirm that a previously crossed band no longer supports the old watch side."""
    if not mark or prior['direction'] != observed['direction']:
        return None
    at, last = prior['bar'], observed['bar']
    if not (0 <= mark[0] <= mark[1] < at < last == len(bars) - 1):
        return None
    grades = prior['grades']
    if (grades['dl'] != 'S' or any(grades[k] not in ('S','A','B') for k in ('pt','lk','ty','dn'))):
        return None
    sign = 1 if prior['direction'] == 'long' else -1
    inner, outer = sorted(sign * level for level in mark[-2:])
    launch = bars[at]
    if not sign * launch['Open'] <= inner < outer < sign * launch['Close']:
        return None
    post = [sign * bar['Close'] for bar in bars[at+1:]]
    if len(post) < 5 or max(post[-3:]) > outer:
        return None
    tests = [i for i in range(len(post)-1) if max(post[i:i+2]) < inner]
    if not tests:
        return None
    after_reclaim = bars[at+3+tests[-1]:]
    # A new body moving with the historical departure makes the earlier
    # recovery insufficient. A gap outside followed only by bodies moving
    # back toward the band is still a recovery under observation.
    if any(sign * bar['Close'] > outer and sign * (bar['Close'] - bar['Open']) > 0
           for bar in after_reclaim):
        return None
    pressure, windows = current_pressure(bars)
    if any(sign * value >= 0 for value in (pressure, windows[8], windows[24])):
        return None
    retest = at + 1 + tests[-1]
    return {'old_point_k':at+1, 'old_side':prior['direction'], 'old_entry_sha':prior['entry_sha'],
            'platform':list(mark), 'cross_body':[launch['Open'],launch['Close']],
            'opposite_side_closes_k':[retest+1,retest+2], 'latest_closes_k':[last-1,last+1],
            'latest_closes':[bar['Close'] for bar in bars[-3:]], 'pressure':pressure,
            'pressure_by_window':windows, 'current_side':'short' if sign>0 else 'long'}


def observe_entry(bars, prediction, pool):
    """Use the chart cutoff for the as-of-market question, with automatic direction."""
    index, direction = prediction['bar'], prediction['direction']
    last = len(bars) - 1
    pressure, windows = current_pressure(bars)
    grades = prediction['grades']
    supported = grades['dl'] == 'S' and all(grades.get(dim) in ('S','A','B') for dim in ('pt','lk'))
    proposed_side = 'long' if pressure > 0 else 'short'
    # An older unqualified historical move supplies little evidence for the
    # current watch side. Prefer the price tendency of the visible close.
    use_pressure = bool(pressure) and (not supported or abs(pressure) >= 0.55)
    side = proposed_side if use_pressure else direction
    accepted = reclaim_direction(bars) if not supported else None
    if accepted is not None:
        side = accepted['side']
    proposed = (last, side)
    if proposed not in pool:
        raise ValueError('最新已闭合收线的候选方向不完整')
    return proposed, {'decision': 'as_of_cutoff', 'prior_k': index+1, 'prior_side': direction,
                      'prior_dl': grades['dl'], 'qualified_prior': supported,
                      'current_k': last+1, 'current_side': side,
                      'pressure': pressure, 'pressure_by_window': windows,
                      'side_is_uncertain': abs(pressure) < 0.15 and not accepted,
                      'accepted_reclaim': accepted}

from datetime import date

def settled_after_old_unqualified_observation(bars, point):
    index = point['bar']
    if (point['grades'].get('dl') != 'C' or point['group'] != '近两周没机会'
            or not 24 <= index < len(bars) - 1):
        return None
    start_day = date.fromisoformat(bars[index]['time'][:10])
    last_day = date.fromisoformat(bars[-1]['time'][:10])
    elapsed = (last_day - start_day).days
    if elapsed < 14:
        return None
    unit = median(bar['High'] - bar['Low'] for bar in bars[index-24:index])
    if unit <= 0:
        return None

    sessions = [(day, [row['Close'] for row in rows])
                for day, rows in groupby(bars[index:], key=lambda row: row['time'][:10])]
    if len(sessions) < 6:
        return None
    evidence = []
    for count in (2, 3):
        early = sessions[:count]
        late = sessions[-count:]
        early_median = median(value for _, closes in early for value in closes)
        late_median = median(value for _, closes in late for value in closes)
        evidence.append({'old_sessions': [day for day, _ in early],
                         'current_sessions': [day for day, _ in late],
                         'old_close_median': early_median, 'current_close_median': late_median,
                         'movement_in_typical_ranges': (late_median - early_median) / unit})
    changes = [view['movement_in_typical_ranges'] for view in evidence]
    if (min(changes) < 1.5 and max(changes) > -1.5):
        return None
    return {'calendar_days': elapsed, 'prior_k': index+1, 'prior_side': point['direction'],
            'typical_range': unit, 'price_stage_checks': evidence}


def confirmed_reverse_after_price_excursion(bars, point):
    at = point['bar']
    last = len(bars) - 1
    side = point['direction']
    if (point['grades'].get('dl') != 'C' or point['group'] != '近两周没机会'
            or at < 32 or last - at < 20 or side not in ('long', 'short')):
        return None

    sign = 1 if side == 'long' else -1
    outward, inward = ('High', 'Low') if sign == 1 else ('Low', 'High')
    turn_kind = 'high' if sign == 1 else 'low'
    direction = 'short' if sign == 1 else 'long'
    unit = median(row['High'] - row['Low'] for row in bars[at-24:at])
    if unit <= 0:
        return None
    close = [sign * row['Close'] for row in bars]
    prior_edge = max(sign * row[outward] for row in bars[at-32:at])
    if close[at] <= prior_edge or min(close[at+1:at+3]) <= prior_edge:
        return None
    opposite_edge = sign * bars[at][inward]
    if max(close[-6:]) >= opposite_edge or close[-1] >= opposite_edge - unit:
        return None

    from pandas import DataFrame
    from core.analyzer.structure_cycles import confirmed_swings

    frame = DataFrame(bars)
    matches = []
    for scale in (2.0, 2.5):
        items, _ = confirmed_swings(frame, scale)
        turns = [(k, seen) for k, role, seen in items
                 if role == turn_kind and at < k < seen <= last-5
                 and sign * bars[k][outward] >= close[at] + unit]
        if not turns:
            return None
        matches.append(turns[-1])
    if matches[0][0] != matches[1][0]:
        return None
    turn = matches[0][0]
    return {'prior_k': at+1, 'prior_side': side, 'old_range_outside': sign * prior_edge,
            'confirmed_turn_k': turn+1, 'confirmed_in_k': [seen+1 for _, seen in matches],
            'opposite_displacement_edge': sign * opposite_edge, 'current_k': last+1,
            'current_side': direction}


def opposing_gap_candidate(bars, at, side, end, shifts):
    if not 89 <= end < at <= len(bars)-1:
        return None
    sign = 1 if side == 'long' else -1
    keep_low = 'High' if sign == 1 else 'Low'
    for gap, move in sorted(shifts(bars, end-89, end).items(), reverse=True):
        if not 12 <= end-gap < 90:
            continue
        if sign * move['whole_bar_near'] >= sign * move['older_edge']:
            continue
        gap_unit = median(row['High']-row['Low'] for row in bars[gap-24:gap])
        if gap_unit <= 0:
            continue
        accepted = list(range(gap, gap+12))
        old_edge = sign*move['older_edge']
        if any(sign*bars[k][keep_low] >= old_edge for k in accepted):
            continue
        return {'gap': gap, 'end': end, 'price_unit':gap_unit,
                'whole_gap_old_edge':move['older_edge'], 'twelve_outside':accepted}
    return None


def deep_separation_without_new_platform(bars, at, side, end, move, platform, rounds):
    left, old_end, low, high = platform
    sign = 1 if side == 'long' else -1
    near, far = sorted((sign*low, sign*high))
    depth_key = 'High' if sign == 1 else 'Low'
    gap = move['gap']
    if not 0 <= left < gap < end <= old_end <= at or not 0 < low <= high:
        return None
    if near - max(sign*bars[k][depth_key] for k in move['twelve_outside']) < 2*move['price_unit']:
        return None
    if sign*bars[at]['Close'] <= far:
        return None
    before = rounds(bars, left, gap, (low, high), side)
    after = rounds(bars, gap, end+1, (low, high), side)
    if len(before) < 3 or after:
        return None
    returned = next((k for k in range(gap+12, end+1) if sign*bars[k][depth_key] >= near), None)
    if returned is None:
        return None
    return {'start':gap, 'end':end, 'source':'曾跳空远离旧平台且连续在旧价带外成交，回到价带后未完成独立试价',
            'first_gap_bar':gap+1, 'first_return_to_band':returned+1, 'old_dl_platform':list(platform),
            'former_rounds':before, 'new_rounds':after, 'whole_gap_old_edge':move['whole_gap_old_edge'],
            'consecutive_candles_outside':[move['twelve_outside'][0]+1,move['twelve_outside'][-1]+1]}


def direction_when_old_floor_remains_unrecovered(bars, side):
    if side not in ('long', 'short') or len(bars) < 145:
        return None
    from pandas import DataFrame
    from core.analyzer.structure_cycles import confirmed_swings

    # Positive prices indicate the old range before the opposite leg.
    sign = 1 if side == 'short' else -1
    floor_role, crest_role = ('low', 'high') if sign > 0 else ('high', 'low')
    low, high = ('Low', 'High') if sign > 0 else ('High', 'Low')
    unit = median(bar['High'] - bar['Low'] for bar in bars[-25:-1])
    if unit <= 0:
        return None
    current = len(bars) - 1
    frame = DataFrame(bars)
    points = []
    for scale in (2.0, 2.5):
        shapes, _ = confirmed_swings(frame, scale)
        points.append({(k, role): seen for k, role, seen in shapes if k >= current-140})
    shared = sorted(set(points[0]) & set(points[1]))
    fine_sets = []
    for scale in (1.0, 1.5):
        shapes, _ = confirmed_swings(frame, scale)
        fine_sets.append({(k, role) for k, role, seen in shapes if seen <= current})
    fine_points = sorted(fine_sets[0] & fine_sets[1])
    floors = [k for k, role in shared if role == floor_role]
    for older, newer in reversed(list(zip(floors, floors[1:]))):
        price = sign * bars[older][low]
        turn = sign * bars[newer][low]
        if not 12 <= current-newer <= 80 or price-turn < 3*unit:
            continue
        crests = [k for k, role in shared if role == crest_role and older < k < newer]
        if not crests:
            continue
        close = sign * bars[current]['Close']
        if max(sign * row[high] for row in bars[newer+1:]) > price - 0.15*unit:
            continue
        if close > price - unit:
            continue

        # A substantial whole-range gap can create a different market structure.
        if any(sign * (bars[k-1][low] - bars[k][high]) >= 3 * unit
               for k in range(older+1, newer+1)):
            continue

        # A subsequent advance beyond its own first countertrend swing leaves
        # a meaningful competing observation even inside the old wide range.
        counter = next((k for k, role in fine_points if k > newer and role == crest_role), None)
        if counter is not None and any(k > counter and role == floor_role for k, role in fine_points):
            edge = sign * bars[counter][high]
            prices = [sign * row['Close'] for row in bars[max(counter+1, current-14):]]
            if close >= edge - 0.25 * unit and any(
                    min(prices[i:i+3]) > edge + 0.15 * unit for i in range(len(prices)-2)):
                continue

        return {'side':side, 'former_floor_k':older+1, 'current_floor_k':newer+1,
                'between_crest_k':crests[-1]+1, 'old_floor':sign*price, 'current_floor':sign*turn,
                'confirmed_at':[observed[(newer,floor_role)]+1 for observed in points]}
    return None


def current_close_after_small_unqualified_move(bars, point):
    at = point['bar']
    last = len(bars) - 1
    side = point['direction']
    if (last - at != 1 or at < 24 or side not in ('long', 'short')
            or point['grades'].get('dl') != 'C' or point['group'] != '近两周没机会'):
        return None
    sign = 1 if side == 'long' else -1
    high = 'High' if sign == 1 else 'Low'
    window = bars[at-24:at]
    unit = median(bar['High'] - bar['Low'] for bar in window)
    if unit <= 0:
        return None
    edge = max(sign * bar[high] for bar in window)
    opening = sign * bars[at]['Open']
    first_close = sign * bars[at]['Close']
    current = sign * bars[last]['Close']
    last_opening = sign * bars[last]['Open']
    advance = first_close - sign * bars[at-1]['Close']
    if (not opening <= edge < first_close <= current
            or not 0 < first_close-opening < unit or not 0 < advance < unit
            or current-edge >= unit or abs(current-last_opening) >= unit):
        return None
    return {'prior_k':at+1, 'current_k':last+1, 'direction':side, 'earlier_edge':sign*edge,
            'prior_close':sign*first_close, 'current_close':sign*current, 'typical_bar_range':unit}


def confirmed_one_price_after_unqualified_move(bars, point):
    last = len(bars)-1
    at = point['bar']
    side = point['direction']
    if (not 2 <= last-at <= 4 or side not in ('long', 'short')
            or point['grades'].get('dl') != 'C' or point['group'] != '近两周没机会'):
        return None
    sign = 1 if side=='long' else -1
    value = bars[-1]['Close']
    if sign * (value-bars[at]['Close']) <= 0 or bars[at]['High']==bars[at]['Low']:
        return None
    for bar in bars[-2:]:
        if bar['Volume'] <= 0 or not bar['Open']==bar['High']==bar['Low']==bar['Close']==value:
            return None
    return {'prior_k':at+1,'current_k':last+1,'direction':side,
            'traded_one_price':value,'one_price_k':[last,last+1],
            'one_price_volume':[bar['Volume'] for bar in bars[-2:]]}


def confirmed_recovery_inside_new_price_stage(bars, stage, current):
    movement = [part['movement_in_typical_ranges'] for part in stage['price_stage_checks']]
    sign = 1 if min(movement) > 0 else -1
    side = 'long' if sign == 1 else 'short'
    if current['grades'].get('dl') != 'C' or current['direction'] == side:
        return None
    lower, upper = ('Low','High') if sign == 1 else ('High','Low')
    unit = median(row['High'] - row['Low'] for row in bars[-25:-1])
    if unit <= 0:
        return None
    current_bar = len(bars) - 1
    turn = min(range(current_bar-5, current_bar-1), key=lambda k: sign * bars[k][lower])
    floor = sign * bars[turn][lower]
    edge = max(sign * bar[upper] for bar in bars[turn-2:turn])
    newest = bars[-2:]
    close = min(sign * bar['Close'] for bar in newest)
    if (close - edge < 0.25 * unit or close - floor < 1.5 * unit
            or min(sign * bar[lower] for bar in newest) <= floor):
        return None
    return {'side':side, 'turn_k':turn+1, 'turn_price':sign*floor, 'previous_local_edge':sign*edge,
            'confirm_close_k':[current_bar,current_bar+1],
            'closing_beyond_previous_local_edge_in_ranges':(close-edge)/unit}


def newly_settled_gap_after_unqualified_move(bars, point, repricing):
    last = len(bars) - 1
    at = point['bar']
    side = point['direction']
    if (last-at < 14 or side not in ('long','short') or point['grades'].get('dl') != 'C'
            or point['group'] != '近两周没机会'):
        return None
    sign = 1 if side=='long' else -1
    low, high = ('Low','High') if sign==1 else ('High','Low')
    changes = repricing(bars, at+3, last)
    for k, proof in sorted(changes.items(), reverse=True):
        if k-at < 3 or last-k > 24 or len(proof['closure_evidence']) < 12:
            continue
        unit = median(row['High'] - row['Low'] for row in bars[k-24:k])
        if unit<=0:
            continue
        old_edge = sign * proof['older_edge']
        lower = sign * bars[k][low]
        breakout_high = sign * bars[k][high]
        if lower-old_edge < unit:
            continue
        if min(sign*row[low] for row in bars[k:]) <= old_edge:
            continue
        if min(sign*row['Close'] for row in bars[-3:]) <= breakout_high+unit:
            continue
        return {'prior_k':at+1,'direction':side,'new_gap_k':k+1,'current_k':last+1,
                'former_outside_edge':sign*old_edge,'new_whole_gap_side':sign*lower,
                'settled_closes':len(bars)-k,'new_gap_range_high':sign*breakout_high}
    return None


def elapsed_launch(chart, result, mark):
    from statistics import median

    prediction = result['prediction']
    prior = result['ty_observation']
    grades = prediction['grades']
    passing = ('S', 'A', 'B')
    if (prediction['group'] == '近两周没机会'
            or grades['dl'] != 'S'
            or grades['sf'] not in ('1st','2nd')
            or not all(grades[dim] in passing for dim in ('pt','lk','ty','dn'))
            or (result.get('platform_revisit_evidence') or {}).get('reason')
               == 'completed_platform_revisit_in_reach'):
        return None
    bars = chart['bars']
    start, side = prior.get('launch'), prediction['direction']
    last = len(bars)-1
    at = prediction['bar']
    if start is None or not 24 <= start <= at < last or last-start < 3 or not mark:
        return None
    left, end, low, high = mark
    if not 0 <= left <= end < start or not 0 < low <= high:
        return None

    sign = 1 if side == 'long' else -1
    far, near = ('High','Low') if sign == 1 else ('Low','High')
    edge = sign * (high if sign == 1 else low)
    launch = bars[start]
    unit = median(row['High']-row['Low'] for row in bars[start-24:start])
    if unit <= 0:
        return None
    if not sign*launch['Open'] <= edge < sign*launch['Close']:
        return None
    later = bars[start+1:last+1]
    if any(sign*bar[near] <= edge for bar in later):
        return None
    terminal = bars[last]
    origin_extreme = sign*launch[far]
    if sign*terminal[near] <= origin_extreme or sign*terminal['Close']-origin_extreme < unit:
        return None
    return {'closed_launch_k': start+1, 'qualified_entry_k':at+1,'cutoff_k':last+1,
            'direction':side,'prior_band':[low,high], 'parent':[left+1,end+1],
            'launch_extreme':sign*origin_extreme, 'terminal_price':terminal['Close'],
            'no_recontact_candles':len(later),'median_candle_range':unit}


def review_cutoff_group(market, result, observation, retained):
    prediction = result['prediction']
    if prediction['group'] == '近两周没机会' or prediction['bar'] == len(market['bars'])-1:
        return result
    grades = prediction['grades']
    if grades['dl'] != 'S' or grades['dn'] not in ('S','A','B'):
        return result
    mark = (result.get('basis') or {}).get('pt_mark') or retained(market,prediction)
    proof = elapsed_launch(market,result,mark)
    if proof is None:
        return result

    cutoff = observation()
    current = cutoff['prediction']
    if current['bar'] != len(market['bars'])-1:
        raise ValueError('机会核验未使用冻结末根')
    if cutoff.get('observation_purpose') not in ('as_of_cutoff',None):
        raise ValueError('机会核验回执用途不符')
    proof.update(observation_entry_sha=current['entry_sha'],
                 observation_side=current['direction'],observation_grades=current['grades'],
                 historical_group=prediction['group'],cutoff_group=current['group'])
    return {**result,'cutoff_opportunity_confirmation':proof,
            'prediction':{**prediction,'group':current['group']}}


def confirm_retained_launch(market, result, no_launch, retained):
    from core.teacher_v3_release import confirmation_clock

    p = result['prediction']
    grades = p['grades']
    at, side = p['bar'], p['direction']
    tail = result['ty_observation']
    if (grades['dl'] != 'S' or grades['sf'] not in ('1st','2nd')
            or not all(grades[d] in ('S','A','B') for d in ('pt','lk','ty','dn'))
            or tail.get('launch') != at or not tail.get('span')):
        return result
    mark = (result.get('basis') or {}).get('pt_mark') or retained(market,p)
    if mark is None:
        return result
    start, end, low, high = mark
    first, last = tail['span']
    if not (0 <= start <= end < at and 0 < low <= high and 0 < first <= last < at):
        return result
    band = [low,high]
    timeline = confirmation_clock(market['bars'],band,(first,at),side)['bars']
    if any(row['close_beyond'] for row in timeline):
        return result

    revised = no_launch(market, result, {'band':band})
    if revised is result:
        return result
    q = revised['prediction']
    if any(p[key]!=q[key] for key in ('bar','direction','entry_sha')):
        raise ValueError('复核实际平台后移动了历史评级入口')
    proof = {'nominal_launch_k':at+1,'historical_side':side,'calculation_prefix':p['entry_sha'],
             'parent':[start+1,end+1],'band':band,'close':market['bars'][at]['Close'],
             'before_group':p['group'], 'native_regrade':q['grades']}
    return {**revised,'retained_band_launch_confirmation':proof}


def cutoff_for_uncrossed_platform(market,result,observe):
    proof = result.get('retained_band_launch_confirmation')
    if proof is None:
        return result
    old = result['prediction']
    if proof['before_group'] == '近两周没机会':
        return result
    cutoff = observe()
    current = cutoff['prediction']
    if current['bar'] != len(market['bars'])-1:
        raise ValueError('机会等级复核未使用最新收线')
    return {**result,'retained_band_launch_confirmation':{
                **proof,'cutoff_k':current['bar']+1,'cutoff_side':current['direction'],
                'checked_cutoff_group':current['group'],'checked_cutoff_sha':current['entry_sha']},
            'prediction':{**old,'group':current['group']}}


def install(runtime, qualification, native_sha, reversal_module, rerate):
    namespace = runtime['rate'].__globals__
    previous = namespace['load_candidate']
    reversal = runpy.run_path(reversal_module)
    restored_helpers = {'confirmed_outer_zone': (str(VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/pt_distinct_trade_before_next_open.py'), '46b4148f874e79b9f86313d51f47b8c695228e881824fd1c2906a5d780fae778'), 'first_completed_rotation': (str(VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/dl_reoccupation_before_departure.py'), 'ccd0cb90f37e8b25aaf6efd5b0f7af0873dfdf811e3a77accda894b93d7ac73b'), 'same_confirmed_contour': (str(VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/lk_continuity_of_occupied_tail.py'), '6b4858a36bb9fcf09679b347cafb973f1609c8214dca347dee9550bbdb2847f9'), 'earlier_moves_rejected': (str(VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/sf_reoccupation_of_established_range.py'), '38144815ac49d589ac2f428ef98371ffc766b9c3c027e5404e6f15dc9a13c7bf')}
    for method, (filename, expected) in restored_helpers.items():
        path = Path(filename)
        if not matches_source_sha(path, expected):
            raise ValueError('旧整理的独立回试复核依赖摘要不符')
        restored_helpers[method] = runpy.run_path(filename)[method]
    active = ContextVar('dl_recovered_parent_request', default=None)
    request = ContextVar('gt_observation_purpose', default=None)
    purpose = os.environ.get('ZQ_GT_OBSERVATION_TASK', 'historical_entry')
    if purpose not in ('historical_entry', 'as_of_cutoff'):
        raise ValueError('未知的 GT 评级观察用途')
    rate_market = namespace['rate']
    retained_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py')
    if not matches_source_sha(retained_path, 'd68c6d4402bed0eeb565049b3b8198a05d3a5376654700c8745a03cc6befe864'):
        raise ValueError('活动机会平台凭据摘要不一致')
    retain = runpy.run_path(str(retained_path))['retained_platform']
    watch_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-postrelease-band-watch/current_watch_rule.py')
    if not matches_source_sha(watch_path, '2e37fc2e3ca82214ccc8b342d724f0dd7fb9af1798e91c3cd40c8a6f3ac32a5e'):
        raise ValueError('未确认启动的原复核依赖摘要不一致')
    recompute = runpy.run_path(str(watch_path))['reject_unconfirmed_launch']

    def qualify_on_retained(market, result, facts):
        from 完整窗口介入 import upstream
        worker = upstream.clock.runtime()
        with worker.deps.threadpool_limits(limits=1):
            return recompute(worker, market, result, facts)

    watch_recovery_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recheck-terminal-wait-on-retained-platform/watch_same_band_after_rejected_crossing.py')
    if not matches_source_sha(watch_recovery_path, '065f3dcd0fa4260145c84e09962b71e37b7edf6c7b0866f6e81b666b57cd4429'):
        raise ValueError('同段等待复核依赖摘要不符')
    resumed_wait = runpy.run_path(str(watch_recovery_path))['resumed_wait']

    def check_resumed_wait(market, result):
        proof = result.get('retained_band_launch_confirmation')
        if proof is None:
            return result
        left, end = proof['parent']
        mark = [left - 1, end - 1, *proof['band']]
        waiting = resumed_wait(market, result, mark)
        if waiting is None:
            return result
        return {**result, 'prediction': {**result['prediction'], 'group': '近2周有机会'},
                'current_watch_evidence': waiting}

    def fixed_retained(market, point):
        from 完整窗口介入 import upstream
        return retain(upstream.clock.runtime(), market, point)

    @lru_cache(maxsize=1)
    def load():
        evaluate, digest = previous()
        from 完整窗口介入 import upstream
        from scripts.v3_benchmark.modular_v5.facts import plain
        from v3_entry_events import measure_entry

        upstream.cold.__globals__['weights']()
        worker = upstream.clock.runtime()
        implementation = type(worker.ty.sf.lk.pt.release)
        native = implementation.rate
        source = Path(inspect.getsourcefile(native))
        if not matches_source_sha(source, native_sha):
            raise ValueError('DL 恢复候选原生依赖摘要不一致')

        def rerate_at_parent(chart, pred, at_point, apply_short, candidates, force_at):
            coordinate = (pred['bar'], pred['direction'])
            current = request.get()
            if (current is not None and current[3] == 'as_of_cutoff'
                    and (chart is current[0] or chart == current[0])):
                point, evidence = observe_entry(chart['bars'], pred, candidates)
                current[1].append(evidence)
                reclaim = None
                if (evidence['qualified_prior'] and coordinate[0] < point[0] and coordinate[1] == point[1]
                        and all((value < 0) == (coordinate[1] == 'long') and value != 0
                                for value in (evidence['pressure'], evidence['pressure_by_window'][8],
                                              evidence['pressure_by_window'][24]))):
                    token = request.set(None)
                    try:
                        mark = fixed_retained(chart, pred)
                    finally:
                        request.reset(token)
                    reclaim = reclaim_qualified_historical_band(
                        chart['bars'], pred, mark, {'bar':point[0], 'direction':point[1]})
                    if reclaim is not None:
                        point = point[0], reclaim['current_side']
                if point != coordinate:
                    pred, _ = apply_short(at_point(point), point, {})
                    coordinate = (pred['bar'], pred['direction'])
                if reclaim is not None:
                    evidence['current_side'] = coordinate[1]
                    record = {'reclaimed_qualified_history':reclaim,
                              'verified_in_original_chain':coordinate==point}
                    if record not in current[1]:
                        current[1].append(record)
            if current is not None and current[3] == 'historical_entry' and current[2] is not None:
                if chart is current[0] or chart == current[0]:
                    point = current[2]
                    if point not in candidates:
                        raise ValueError('重排目标缺少原生候选')
                    if point != coordinate:
                        pred, _ = apply_short(at_point(point), point, {})
                        coordinate = (pred['bar'], pred['direction'])
            context = active.get()
            if context is not None:
                wanted_market, reference = context
                if (chart is wanted_market or chart == wanted_market) and coordinate == reference:
                    return force_at(coordinate)
            return pred

        body = dedent(inspect.getsource(native))
        seam = '    final_point = point_of(pred)\n'
        assert body.count(seam) == 1 and '_rerate_recovered_balance' not in native.__globals__
        native.__globals__['_rerate_recovered_balance'] = rerate_at_parent
        bindings = {}
        body = body.replace(seam, ("    pred = _rerate_recovered_balance(ds, pred, at_point, "
                                   "apply_short, pool, lambda point: at(self.engine, ds, menu(), point, 'S'))\n" + seam))
        exec(compile(body, str(source), 'exec'), native.__globals__, bindings)
        implementation.rate = bindings['rate']

        def revise_sf_if_rejected(market, rating):
            p = rating['prediction']
            prior = p['grades']
            if prior['dl'] != 'S' or prior['sf'] != '2nd':
                return rating
            at, side = p['bar'], p['direction']
            try:
                with worker.deps.threadpool_limits(limits=1):
                    raw, ranked, launch = worker.ty.sf.base.read(market, p)
                    context, spans, _, _ = worker.ty.engine.observations(market, at, side)
                    if raw['sha'] != p['entry_sha'] or worker.deps.digest(context.dataset) != p['entry_sha']:
                        raise ValueError('SF 原有推进证据与额定收线不一致')
                    mark = (rating.get('basis') or {}).get('pt_mark') or fixed_retained(market, p)
                    proof = mixed_failed_attempts(market['bars'], p, mark, spans.get('selected_structure'),
                                                  launch, ranked)
                    if proof is None:
                        return rating
                    menu = worker.ty.engine.menu(market)
                    def through_native_rules(sf):
                        fixed = worker.deps.with_reference_letters(
                            worker.ty.sf.base.model.bank, market, menu, p,
                            {'sf':sf, 'pt':prior['pt'], 'lk':prior['lk']})
                        if not fixed['effective']:
                            return None
                        return plain(worker.rate(market,{
                            'input_sha': rating['input_sha'],
                            'prediction': fixed['result'],
                            'sf_observation': {**rating['sf_observation'], 'sf': sf},
                            'basis': rating.get('basis') or {},
                        }))
                    before = through_native_rules('2nd')
                    after = through_native_rules('1st') if before and before['prediction'] == p else None
            except AssertionError as error:
                if worker.ty.editor.__globals__['unsupported_control'](error):
                    return rating
                raise
            if after is None:
                return rating
            prediction = after['prediction']
            if (any(prediction[key] != p[key] for key in ENTRY)
                    or any(prediction['grades'][key] != prior[key] for key in ('dl','pt','lk'))
                    or prediction['grades']['sf'] != '1st'):
                return rating
            old_note = rating.get('basis') or {}
            changed = [dim for dim in prior if prior[dim] != prediction['grades'][dim]]
            return {**rating, **after, 'rejected_earlier_sf_probe': proof,
                    'basis': {**old_note, 'sf_line': '旧区间仅单根外收并跌回，后来的区内尝试未形成独立释放。',
                              'changed_dimensions': list(dict.fromkeys((*old_note.get('changed_dimensions',()),*changed)))}}



        def stabilize_restored_contour(market, after, proof, platform, departure):
            from unittest.mock import patch
            from scripts.v3_benchmark.modular_v5 import lk_ab_partial_runtime as partial

            prediction = after['prediction']
            grades = prediction['grades']
            if grades['lk'] != 'C' or grades['pt'] not in ('A','B') or not departure:
                return after
            bars = market['bars']
            tail = restored_helpers['same_confirmed_contour'](bars,proof['parent'],proof['occupation'])
            if not tail:
                return after
            at,side = prediction['bar'],prediction['direction']
            engine = worker.ty.engine
            original_c, original_ab = partial.evaluate_C,partial.evaluate

            def native_contour(window):
                c_events,ab_events = [],[]
                def measure_c(observation, model):
                    output = original_c(observation,model)
                    if observation:
                        c_events.append((list(observation['span']),output))
                    return output
                def measure_ab(observation, model, policy):
                    output = original_ab(observation,model,policy)
                    if observation:
                        ab_events.append((list(observation['span']),output))
                    return output
                with (qualification['use_selected_band'](engine,worker,prediction,window),
                      patch.object(partial,'evaluate_C',measure_c),patch.object(partial,'evaluate',measure_ab)):
                    p = worker.deps.at(worker.ty.bank,market,engine.menu(market),(at,side))
                if any(p[key]!=prediction[key] for key in ENTRY) or p['grades']['dl']!='S' or p['grades']['pt']!=grades['pt']:
                    return None
                c = [row for span,row in c_events if span==window['span']]
                ab = [row for span,row in ab_events if span==window['span']]
                if not c or not ab or not all(word.get('grade')=='B' for word in ab):
                    return None
                if any(word!=c[0] for word in c):
                    return None
                return {'lk':p['grades']['lk'],'c_evidence':c[0]}

            previous_window = {**platform,'span':[platform['span'][0],tail['prior_equivalent_k']-1]}
            with worker.deps.threadpool_limits(limits=1):
                prior = native_contour(previous_window)
                current = native_contour(platform)
                if (not prior or not current or prior['lk']!='B' or current['lk']!='C'
                        or prior['c_evidence']['confirmed_C'] or not current['c_evidence']['confirmed_C']):
                    return after
                with qualification['use_selected_band'](engine,worker,prediction,platform):
                    menu = engine.menu(market)
                    release, ranked, launch = worker.ty.sf.base.read(market,prediction)
                    if release['sha'] != prediction['entry_sha']:
                        raise ValueError('恢复整理的先行推进证据与额定收线不一致')
                    source = restored_helpers['earlier_moves_rejected'](
                        bars,side,platform['span'],platform['band'],launch,at,combined_runs(ranked),
                        proof['occupation'],departure)
                    def regrade(sf):
                        letters = {'pt':grades['pt'],'lk':'B'}
                        if sf is not None:
                            letters['sf'] = sf
                        rescored = worker.deps.with_reference_letters(
                            worker.ty.sf.base.model.bank,market,menu,prediction,letters)
                        if not rescored['effective']:
                            return None
                        value = rescored['result']
                        return plain(worker.rate(market,{**after,'prediction':value,
                            'sf_observation':{**after['sf_observation'],'sf':value['grades']['sf']}}))
                    corrected = regrade(None)
                    if corrected is None:
                        return after
                    changed = corrected['prediction']
                    sf_revised = False
                    if changed['grades']['sf']=='2nd' and source is not None:
                        controlled = regrade('2nd')
                        first_release = regrade('1st') if controlled and controlled['prediction']==changed else None
                        if first_release and first_release['prediction']['grades']['sf']=='1st':
                            corrected = first_release
                            changed = corrected['prediction']
                            sf_revised = True
            if (any(changed[key]!=prediction[key] for key in ENTRY)
                    or changed['grades']['lk']!='B'
                    or any(changed['grades'][dim]!=grades[dim] for dim in ('dl','pt'))):
                return after
            basis = {**(corrected.get('basis') or {}), **(after.get('basis') or {})}
            touched = [key for key,value in grades.items() if changed['grades'][key]!=value]
            basis['changed_dimensions'] = list(dict.fromkeys((*basis.get('changed_dimensions',()),*touched)))
            basis['lk_line'] = '末根实体及影线仍在已恢复区间，已确认转折保持，轮廓按原同段复核。'
            if sf_revised:
                basis['sf_line'] = '早段推进分别属于整理起点、迅速回到原区的试探和恢复既有低价区。'
            return {**after,**corrected,'basis':basis,
                    'restored_contour_stability':{'tail':tail,'prior':prior,'current':current},
                    'restored_range_prior_moves':source if sf_revised else None}

        def recover_previously_occupied_range(job, rating):
            from pandas import DataFrame
            from core.analyzer.structure_cycles import SCALES, confirmed_swings

            market = job['chart']
            bars = market['bars']
            prediction = rating['prediction']
            at, side = prediction['bar'], prediction['direction']
            if at < 95:
                return None
            proposed = int(measure_entry(bars[:at+1],side)['proposal_bars'])
            end = at-proposed
            rejected = reversal['adverse_repricing_before_reoccupation'](bars,at,side,end)
            if rejected is None:
                return None
            occupation = reversal['_reoccupied_older_shelf'](bars,at,side,end,rejected)
            if occupation is None or reversal['completed_reversal'](bars,at,side,end):
                return None
            if reversal['release_without_rebuilt_balance'](bars,at,side):
                return None
            shelf_start = occupation['previous_occupation_k'][0][0]-1
            start = shelf_start
            stop = occupation['before_latest_move_k']-1
            frame = DataFrame(bars[:at])
            turns = [(scale,confirmed_swings(frame,scale)[0]) for scale in SCALES[-2:]]
            departure = restored_helpers['first_completed_rotation'](bars,occupation)
            if departure and stop-departure['start']+1>=90:
                start = departure['start']
            evidence = []
            for start in dict.fromkeys((start,shelf_start)):
                measures = [(scale,contained_evidence(bars,start,stop,at,pivots,occupation))
                            for scale,pivots in turns]
                if all(proof is not None for _,proof in measures):
                    evidence = [{'scale':scale,'rotations':proof['rotation_ends'],
                                 'common_zone':proof['common_zone']} for scale,proof in measures]
                    break
            if not evidence:
                return None
            platform = restored_helpers['confirmed_outer_zone'](bars,start,stop,side,3)
            coordinate = (at,side)
            token = active.set((market,coordinate))
            try:
                if platform:
                    binding = qualification['use_selected_band'](worker.ty.engine,worker,prediction,platform)
                else:
                    binding = qualification['use_recovered_parent'](worker.ty.engine,prediction,(start,stop))
                with binding:
                    updated = evaluate(job)
                    after = updated['new']
                    p = after['prediction']
                    if any(p[key]!=prediction[key] for key in ENTRY) or p['grades']['dl']!='S':
                        return None
                    proof = {'parent':[start,stop],'occupation':occupation,'swings':evidence}
                    if platform:
                        actual = after['prediction']['grades']
                        if actual['pt'] not in ('S','A','B'):
                            return None
                        basis = after.get('basis') or {}
                        after = {**after,'pt_rounds':[[row[0][0],row[-1][1]] for row in platform['rounds']],
                                 'pt_window':[start,stop],
                                 'basis':{**basis,'pt_mark':[start,stop,*platform['band']],
                                          'pt_line':'同段外沿在再次触价前已退离并重新推进，独立回试由开盘确认。'}}
                        proof['pt_evidence'] = platform
                    else:
                        after = verify_recovered_edge_platform(market,after,worker,proof)
                        if (after['prediction']['grades']['pt'] in ('S','A','B')
                                and 'recovered_edge_platform_evidence' not in after):
                            return None
            except AssertionError as error:
                if not worker.ty.editor.__globals__['unsupported_control'](error):
                    raise
                return None
            finally:
                active.reset(token)
            if platform:
                after = stabilize_restored_contour(market,after,proof,platform,departure)
            basis = after.get('basis') or {}
            line = f'启动前回到旧成交区，至少两种尺度确认往返。整理 K{start+1}–K{stop+1} 共 {stop-start+1} 根。'
            return {**updated, 'new':{**after,'reoccupied_consolidation':proof,
                    'basis':{**basis,'dl_line':line}}}

        def check(job):
            carried = evaluate(job)
            result = carried['new']
            corrected = recover_previously_occupied_range(job,result)
            if corrected is not None:
                return corrected
            market, prediction = job['chart'], result['prediction']
            if prediction['grades']['dl'] == 'S':
                bars = market['bars']
                at, side = prediction['bar'], prediction['direction']
                motion = measure_entry(bars[:at + 1], side)
                end = at - int(motion['proposal_bars'])
                boundary = (confirmed_redeparted_price_layer(bars, at, side, end)
                            or confirmed_rising_crest_then_reset(bars, at, side, end))
                if boundary is None and prediction['grades']['pt'] in ('S','A','B'):
                    move = opposing_gap_candidate(bars, at, side, end, confirmed_repricing)
                    if move is not None:
                        completed_platform_rounds = qualification['completed_platform_rounds']

                        mark = (result.get('basis') or {}).get('pt_mark') or fixed_retained(market, prediction)
                        if mark is not None:
                            boundary = deep_separation_without_new_platform(
                                bars, at, side, end, move, mark, completed_platform_rounds)
                if boundary is not None:
                    stopped = rerate(market, result, boundary)
                    length = end - boundary['start'] + 1
                    line = (f'{boundary["source"]}。'
                            f'本段 K{boundary["start"]+1}–K{end+1} 共 {length} 根。')
                    stopped['basis'] = {**(stopped.get('basis') or {}), 'dl_line':line}
                    return {**carried, 'new': {**stopped, 'dl_boundary':boundary}}
            if prediction['grades']['dl'] != 'C':
                revised = revise_sf_if_rejected(market, result)
                return carried if revised is result else {**carried,'new':revised}
            point = prediction['bar'], prediction['direction']
            with worker.deps.threadpool_limits(limits=1):
                context, spans, _, _ = worker.ty.engine.observations(market, *point)
                if digest(context.dataset) != prediction['entry_sha']:
                    raise ValueError('DL 足长回查与评估前缀不一致')
                proof = grounded_native_balance(market, prediction, spans)
                if proof is None:
                    rotations = edge_rotation(market, *point)
                    if len(rotations) == 1:
                        rotation = rotations[0]
                        start, end = rotation['parent']
                        proof = {'parent': [start - 1, end - 1], 'old_edge_rotation': rotation}
            if proof is None:
                return carried
            prior_boundary = result.get('dl_boundary')
            if prior_boundary is not None and proof['parent'][0] < prior_boundary['start']:
                return carried
            bars = market['bars']
            at, side = point
            proposed_motion = measure_entry(bars[:at+1], side)['proposal_bars']
            end = at - int(proposed_motion)
            # A wider reconstruction has to honor the proven later reset.
            # Rebinding the earlier parent cannot erase that boundary.
            for veto in (reversal['completed_reversal'], reversal['adverse_repricing']):
                cut = veto(bars, at, side, end)
                if cut and proof['parent'][0] < cut['start']:
                    return carried
            cut = reversal['release_without_rebuilt_balance'](bars, at, side)
            if cut and proof['parent'][0] < cut['start']:
                return carried
            token = active.set((market, point))
            try:
                with qualification['use_recovered_parent'](worker.ty.engine, prediction, proof['parent']):
                    repeated = evaluate(job)
                    if 'old_edge_rotation' in proof:
                        revised = repeated['new']
                        if all(revised['prediction'][key] == prediction[key] for key in ENTRY):
                            repeated = {**repeated, 'new': verify_recovered_edge_platform(
                                market, revised, worker, proof)}
            except AssertionError as error:
                # The retained-PT adapter asserts when its preceding DL check
                # rejects the experimental parent. Keep the measured C in this arm.
                frame = error.__traceback__
                while frame.tb_next is not None:
                    frame = frame.tb_next
                source_error = Path(frame.tb_frame.f_code.co_filename).name == '正式入口无改动核验.py'
                rejected = error.args[0] if error.args else None
                if (not source_error or frame.tb_frame.f_code.co_name != 'retain'
                        or not isinstance(rejected, tuple) or len(rejected) != 2
                        or any(not isinstance(grades, dict) or grades.get('dl') != 'C'
                               or grades.get('pt') != '不适用' for grades in rejected)):
                    raise
                return {**carried, 'new': {**result, 'dl_recheck_status': 'stopped_before_pt'}}
            finally:
                active.reset(token)
            rescored = repeated['new']
            updated = rescored['prediction']
            if any(updated[k] != prediction[k] for k in ENTRY) or updated['grades']['dl'] != 'S':
                return carried
            start, end = proof['parent']
            changes = [key for key in updated['grades'] if updated['grades'][key] != prediction['grades'][key]]
            proposed = {**rescored, 'dl_recovered_balance': plain(proof)}
            basis = {**(rescored.get('basis') or {}),
                     'dl_line': f'同一价区已完成交替往返，整理 K{start+1}–K{end+1} 共 {end-start+1} 根。',
                     'changed_dimensions': changes}
            if updated['grades']['pt'] in ('A','B') and not basis.get('pt_mark'):
                query = request.set(None)
                try:
                    with qualification['use_recovered_parent'](worker.ty.engine, updated, (start,end)):
                        mark = fixed_retained(market, updated)
                finally:
                    request.reset(query)
                if mark is not None and start <= mark[0] <= mark[1] <= end < updated['bar']:
                    basis['pt_mark'] = mark
                    proposed['recovered_parent_platform'] = {
                        'entry_sha': updated['entry_sha'], 'parent':[start,end], 'band':mark[2:]}
            proposed['basis'] = basis
            return {**repeated, 'new': proposed}

        return check, digest

    rejected_probe_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/rejected_historical_edge_probe.py')
    if not matches_source_sha(rejected_probe_path, 'ebf825bedb74e38f28c122f846f74c04660665e71a3fd6ad4e8ef3dd706277c2'):
        raise ValueError('失败试探复核依赖摘要不符')
    rejected_edge_probe = runpy.run_path(str(rejected_probe_path))['rejected_edge_probe']

    excursion_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/expired_unqualified_excursion.py')
    if not matches_source_sha(excursion_path, 'b14b29b8edec430b4a1af225694b040caf5911204021511f8ff45b88725f76f5'):
        raise ValueError('再次位移复核依赖摘要不符')
    expired_excursion = runpy.run_path(str(excursion_path))['expired_unqualified_excursion']

    returned_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/returned_after_unqualified_progress.py')
    if not matches_source_sha(returned_path, '0846172035c17d2a3e92623f9401126760e1a46ed26cf57bad73bf39421cebad'):
        raise ValueError('旧动作返回复核依赖摘要不符')
    returned_progress = runpy.run_path(str(returned_path))['returned_after_unqualified_progress']

    session_reprice_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/session_reprice_after_unqualified_move.py')
    acceptance_path = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/acceptance_after_unqualified_displacement.py')
    if (not matches_source_sha(session_reprice_path, '58b8b10957067922a61824b2611b342426ead1d47384ea7fa322d29a6daea07a')
            or not matches_source_sha(acceptance_path, '9734bac0a4481a9f1bb19e05eaddc2c15e63622321706eca1217d244664692cd')):
        raise ValueError('分时成交接受的依赖摘要不符')
    session_reprice = runpy.run_path(str(session_reprice_path))['session_reprice_after_unqualified_move']
    acceptance = runpy.run_path(str(acceptance_path))
    session_observations = (
        ('observe_after_next_session_reprice', session_reprice),
        ('observe_after_renewed_session_acceptance', acceptance['renewed_session_acceptance']),
        ('observe_after_same_session_acceptance', acceptance['same_session_acceptance']),
    )

    def rate(market, release):
        evidence = []

        def original(target=None, role=purpose, trace=None):
            token = request.set((market, evidence if trace is None else trace, target, role))
            try:
                return rate_market(market, release)
            finally:
                request.reset(token)

        result = original()
        point = result['prediction']
        incumbent = point['bar'], point['direction']
        if (purpose == 'historical_entry' and point['grades']['dl'] == 'C'
                and len(market['bars']) - incumbent[0] - 1 >= 4):
            target, rank_proof = choose(market, RANK_PARAMETERS, incumbent)
            if target != incumbent:
                retained = retained_price_event(market['bars'],incumbent)
                if retained is not None:
                    target = incumbent
                    rank_proof['retained_price_event'] = retained
                else:
                    pressure,_ = current_pressure(market['bars'])
                    proposed = 'long' if pressure > 0 else 'short'
                    if pressure and incumbent[1] == proposed and target[1] != proposed:
                        target = target[0],proposed
                        rank_proof['direction_confirmed_by_prices'] = proposed
            rank_proof['selected'] = list(target)
            accepted = target == incumbent
            if target != incumbent:
                proposal = original(target)
                replacement = proposal['prediction']
                accepted = (replacement['bar'], replacement['direction']) == target
                if accepted and point['grades']['dl']=='C' and replacement['grades']['dl']=='S':
                    # A different horizon can reveal a consolidation after
                    # an unqualified historical observation. A clock score
                    # cannot turn that later structure into a historical launch.
                    actual_launch = retained_price_event(market['bars'],target)
                    independently_qualified = all(replacement['grades'][dimension] in ('S','A','B')
                                                  for dimension in ('pt','lk','ty','dn'))
                    rank_proof['terminal_formation'] = replacement
                    rank_proof['terminal_launch'] = actual_launch
                    accepted = actual_launch is not None and independently_qualified
                if accepted:
                    result, point = proposal, replacement
            evidence.append({'ranking': rank_proof, 'verified_in_original_chain': accepted})
        if purpose == 'historical_entry' and point['bar'] == len(market['bars']) - 1 and point['grades']['dl'] == 'C':
            at = point['bar']
            terminal_pool = ((at, 'long'), (at, 'short'))
            target, direction_proof = observe_entry(market['bars'], point, terminal_pool)
            if target[1] != point['direction'] and not direction_proof['side_is_uncertain']:
                proposal = original(target)
                revised = proposal['prediction']
                same_stopped_observation = revised['grades']['dl'] == 'C'
                verified = (revised['bar'], revised['direction']) == target and same_stopped_observation
                if verified:
                    result, point = proposal, revised
                evidence.append({'terminal_direction_evidence': direction_proof,
                                 'terminal_proposal': revised,
                                 'verified_in_original_chain': verified})
        at, side = point['bar'], point['direction']
        last = len(market['bars']) - 1
        if (purpose == 'historical_entry' and at >= 67 and (at == last or at <= last - 4)
                and point['grades']['dl'] == 'C'
                and not any(retained_price_event(market['bars'], (k,side)) for k in range(at-2,at+1))):
            bars = market['bars']
            if at == last:
                local_move = (recent_traced_local_move(bars, at, side)
                              or confirmed_swing_support_recovery(bars, side))
            else:
                local_move = (accepted_gap(bars, at, side)
                              or accepted_trading_after_gap(bars, at, side)
                              or continued_departure_after_accepted_gap(bars, at, side))
            if local_move:
                evidence.append({'decision': 'retain_locally_accepted_historical_move',
                                 'older_entry': {key: point[key] for key in ENTRY},
                                 'local_move': local_move})
            else:
                cutoff_trace = []
                candidate = original(role='as_of_cutoff',trace=cutoff_trace)
                observed = candidate['prediction']
                if observed['bar'] != last:
                    raise ValueError('较早未成立的动作重新观察时，未使用图末收线')
                same_stopped_observation = observed['grades']['dl'] == 'C'
                evidence.append({'decision': ('unqualified_historical_without_event' if same_stopped_observation
                                              else 'keep_stopped_history_with_new_cutoff_formation'),
                                 'older_entry': {k:point[k] for k in ENTRY},
                                 'historical_price_event_checked_k': [at-1,at+1],
                                 'current_entry': {k:observed[k] for k in ENTRY},
                                 'current_direction_evidence': cutoff_trace})
                if same_stopped_observation:
                    result, point = candidate, observed
        if purpose == 'historical_entry' and 'dl_boundary' not in result:
            settled = settled_after_old_unqualified_observation(market['bars'], point)
            reversal = confirmed_reverse_after_price_excursion(market['bars'], point)
            if settled is not None or reversal is not None:
                current_trace = []
                current = original(role='as_of_cutoff', trace=current_trace)
                latest = current['prediction']
                if latest['bar'] != last:
                    raise ValueError('重新观察未使用图末收线')
                if settled is not None:
                    settled.update(old_prediction=point, current_trace=current_trace)
                    evidence.append({'distinct_price_stage_after_stopped_observation': settled})
                if reversal is not None:
                    reversal.update(old_prediction=point, current_trace=current_trace,
                                    verified_direction=latest['direction'] == reversal['current_side'])
                    evidence.append({'opposite_price_stage_after_stopped_observation': reversal})
                if settled is not None or reversal['verified_direction']:
                    if settled is not None:
                        local_recovery = confirmed_recovery_inside_new_price_stage(
                            market['bars'], settled, latest)
                        if local_recovery is not None:
                            recovered = original((last, local_recovery['side']))
                            confirmed = recovered['prediction']
                            valid = (confirmed['bar'] == last
                                     and confirmed['direction'] == local_recovery['side']
                                     and confirmed['grades']['dl'] == 'C')
                            evidence.append({'new_area_recovery': local_recovery, 'verified': valid})
                            if valid:
                                current, latest = recovered, confirmed
                    result, point = current, latest

        if purpose == 'historical_entry' and 'dl_boundary' not in result:
            bars = market['bars']
            continuation = (current_close_after_small_unqualified_move(bars, point)
                            or confirmed_one_price_after_unqualified_move(bars, point)
                            or newly_settled_gap_after_unqualified_move(bars, point, confirmed_repricing))
            if continuation is not None:
                latest_trace = []
                current = original(role='as_of_cutoff', trace=latest_trace)
                end_point = current['prediction']
                keep_same_observation = (end_point['bar'] == last
                                         and end_point['direction'] == point['direction']
                                         and end_point['grades']['dl'] == 'C')
                evidence.append({'continuing_unqualified_close': continuation, 'previous': point,
                                 'current_trace': latest_trace, 'verified': keep_same_observation})
                if keep_same_observation:
                    result, point = current, end_point

        if (purpose == 'historical_entry' and point['bar'] == last and point['grades']['dl'] == 'C'
                and not any('continuing_unqualified_close' in row and row['verified'] for row in evidence)
                and 'dl_boundary' not in result
                and not any('opposite_price_stage_after_stopped_observation' in row for row in evidence)):
            bars = market['bars']
            opposite = 'short' if point['direction'] == 'long' else 'long'
            if not (recent_traced_local_move(bars, last, point['direction'])
                    or confirmed_swing_support_recovery(bars, point['direction'])):
                proposal = direction_when_old_floor_remains_unrecovered(bars, opposite)
                if proposal is not None:
                    previous = point
                    revised = original((last, opposite))
                    new_point = revised['prediction']
                    unchanged_entry = (new_point['bar'] == last and new_point['direction'] == opposite
                                       and new_point['grades']['dl'] == 'C')
                    evidence.append({'unrecovered_previous_price_area': proposal, 'previous': previous,
                                     'terminal_proposal': new_point, 'verified_in_original_chain': unchanged_entry})
                    if unchanged_entry:
                        result, point = revised, new_point

        if purpose == 'historical_entry' and 'dl_boundary' not in result:
            rejected = rejected_edge_probe(market['bars'], point)
            decision = 'observe_after_rejected_edge_probe'
            if rejected is None:
                rejected = expired_excursion(market['bars'], point)
                decision = 'observe_after_separate_excursion'
            if rejected is None:
                rejected = returned_progress(market['bars'], point)
                decision = 'observe_after_extension_and_return'
            if rejected is None:
                for method, measure in session_observations:
                    rejected = measure(market['bars'], point)
                    if rejected is not None:
                        decision = method
                        break
            if rejected is not None:
                cutoff_trace = []
                current = original(role='as_of_cutoff', trace=cutoff_trace)
                observed = current['prediction']
                accepted = (observed['bar'] == last and observed['direction'] == point['direction']
                            and observed['grades']['dl'] == 'C'
                            and observed['group'] == '近两周没机会')
                evidence.append({'decision': decision, 'proof': rejected,
                                 'preliminary_entry': point, 'current_entry': observed,
                                 'current_entry_trace': cutoff_trace, 'accepted': accepted})
                if accepted:
                    result, point = current, observed

        grades = point['grades']
        failed = [key for key in ('dl', 'pt', 'lk') if grades[key] == 'C']
        if grades['sf'] == '不适用' and not failed:
            failed.append('sf')
        if failed and point['group'] != '近两周没机会':
            # The standard path is already rejected at this entry. A
            # historical watch tag cannot pass the current opportunity gate.
            result = {**result, 'final_attention_gate': {
                'failed_dimensions': failed, 'previous_group': point['group'],
                'entry_k': point['bar'] + 1}}
            point = {**point, 'group': '近两周没机会'}
            result['prediction'] = point
        if (purpose == 'as_of_cutoff' and not failed and point['group'] == '近两周没机会'
                and any(item.get('decision') == 'as_of_cutoff' and item['prior_k'] < point['bar'] + 1
                        and item['prior_side'] == point['direction'] for item in evidence)):
            prior = original(role='historical_entry', trace=[])
            prediction = prior['prediction']
            proof = prior.get('platform_revisit_evidence') or {}
            if (proof.get('reason') == 'completed_platform_revisit_in_reach'
                    and prediction['group'] == '近2周有机会'
                    and prediction['bar'] < point['bar'] and prediction['direction'] == point['direction']
                    and proof['cutoff'] == point['bar']):
                point = {**point, 'group': prediction['group']}
                result = {**result, 'prediction': point, 'platform_revisit_evidence': proof,
                          'watch_historical_entry': {field: prediction[field] for field in ENTRY}}
        result = confirm_retained_launch(market, result, qualify_on_retained, fixed_retained)
        result = check_resumed_wait(market, result)
        point = result['prediction']
        if purpose == 'historical_entry':
            def observe_cutoff():
                observed = original(role='as_of_cutoff', trace=[])
                confirmed = confirm_retained_launch(market, observed, qualify_on_retained, fixed_retained)
                return check_resumed_wait(market, confirmed)

            if ('retained_band_launch_confirmation' in result
                    and point['bar'] < len(market['bars']) - 1):
                result = cutoff_for_uncrossed_platform(market, result, observe_cutoff)
            else:
                result = review_cutoff_group(market, result, observe_cutoff, fixed_retained)
            point = result['prediction']
            old_grades = point['grades']
            if (4 <= last - point['bar'] <= 24 and point['group'] == '近两周没机会'
                    and old_grades['dl'] == 'S' and old_grades['pt'] in ('S','A','B')
                    and old_grades['lk'] == 'C'):
                current = observe_cutoff()
                now = current['prediction']
                proof = current.get('current_watch_evidence') or {}
                if (now['bar'] == last and now['group'] == '近2周有机会'
                        and (proof.get('reason') == 'formed_same_band_wait_after_controlled_retreat'
                             or (proof.get('reason') == 'retested_unchanged_platform_after_rejected_crossing'
                                 and now['direction'] == point['direction']))):
                    point = {**point,'group':now['group']}
                    result = {**result,'prediction':point,
                              'cutoff_independent_watch':{'cutoff_entry':now,'watch':proof}}
        if purpose == 'as_of_cutoff' and point['bar'] != len(market['bars']) - 1:
            raise ValueError('图末观察被后续入口逻辑移动')
        return {**result, 'observation_purpose': purpose, 'entry_selection': {
            'effective_k': point['bar'] + 1, 'effective_side': point['direction'], 'trace': evidence}}

    namespace['load_candidate'] = load
    namespace['rate'] = rate
    runtime['rate'] = rate
