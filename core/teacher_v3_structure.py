"""Frozen V3 structure and contour evidence, with no teacher labels or inference I/O."""

from itertools import groupby, pairwise
from math import isclose
from statistics import median, quantiles

from pandas import DataFrame

from core.analyzer.structure_cycles import SCALES, confirmed_swings
from core.teacher_v3 import dl_interval_candidates


SCALE = 1.5
SAME, SEPARATE, UNKNOWN = 'one_accumulation', 'separate_phases', 'unclear'
HORIZONS = (12, 24, 40)
CONFIRMATION_BARS = 8


def closing_range_runs(bars, after, last, band):
    """Count consecutive states against one unchanged reference through the cutoff."""
    low, high = band
    if not 0 <= after <= last < len(bars) or low > high:
        raise ValueError('invalid range or cutoff')
    states = ['below' if row['Close'] < low else 'above' if row['Close'] > high else 'inside'
              for row in bars[after:last + 1]]
    runs = []
    offset = after
    for state, values in groupby(states):
        count = sum(1 for _ in values)
        runs.append({'state':state,'span':[offset,offset + count - 1],'length':count})
        offset += count
    return runs


def observed_band_visits(runs):
    """Keep the first observed entry separate from returns after a witnessed exit."""
    first_entry = None
    previous_inside = None
    returns = []
    for run in runs:
        if run['state'] != 'inside':
            continue
        start, end = run['span']
        if previous_inside is None:
            first_entry = start
        else:
            returns.append({'in_band_until': previous_inside,
                            'outside': [previous_inside + 1, start - 1], 'return_at': start})
        previous_inside = end
    return first_entry, returns


def completed_returns(bars, end, band):
    """Keep a return only after a previous in-band close and a one-sided excursion."""
    if not 1 <= end < len(bars):
        raise ValueError('invalid DL right endpoint')
    runs = closing_range_runs(bars, 0, end - 1, band)
    previous_inside = None
    outside = []
    events = []
    for run in runs:
        if run['state'] != 'inside':
            outside.append(run)
            continue
        if previous_inside is not None and len(outside) == 1:
            events.append({'initial_close': previous_inside, 'departure': outside[0]['span'],
                           'side': outside[0]['state'], 'return': run['span'][0]})
        previous_inside = run['span'][1]
        outside.clear()
    return events


def measure(bars, start, split, end, band, *, scale=SCALE):
    if not 0 <= start < split < end < len(bars):
        raise ValueError('comparison outside the frozen chart')
    observed = bars[:end + 1]
    swings, ranges = confirmed_swings(DataFrame(observed), scale)
    turns = {'prior': [], 'bridging': [], 'later': []}
    for index, side, confirmed in swings:
        if index < start:
            continue
        group = 'later' if index >= split else 'bridging' if confirmed >= split else 'prior'
        turns[group].append({'bar': index, 'side': side, 'confirmed_at': confirmed,
                             'close': observed[index]['Close']})
    later = observed[split:]
    extreme = {'low': min(later, key=lambda b: b['Low']), 'high': max(later, key=lambda b: b['High'])}
    # A complete close-return to the tail band is only one form of range evidence.
    visits = [event for event in completed_returns(bars, end, band)
              if start <= event['initial_close'] and event['return'] < split]
    return {'turns': turns, 'scale': scale, 'atr_at_split': float(ranges[split - 1]),
            'later_extrema': {side: {'bar': bar['id'], 'price': bar[side.title()]} for side, bar in extreme.items()},
            'tail_band': band, 'completed_prior_returns': visits}


def vote_from_turns(facts, prior, later):
    atr = facts['atr_at_split']

    def beyond_noise(distance):
        # Equality at the measured ATR must not depend on floating-point subtraction order.
        return distance > atr and not isclose(distance, atr, rel_tol=1e-10, abs_tol=1e-12)

    aligned = any(
        (a['side'], b['side']) == (c['side'], d['side']) and a['side'] != b['side']
        and not beyond_noise(max(abs(a['close'] - c['close']), abs(b['close'] - d['close'])))
        for a, b in zip(prior, prior[1:]) for c, d in zip(later, later[1:]))
    displaced = any(
        beyond_noise((1 if point['side'] == 'high' else -1) * (
            point['close'] - facts['later_extrema'][point['side']]['price'])) for point in prior)
    if aligned == displaced:
        return UNKNOWN
    return SAME if aligned else SEPARATE


def boundary_turn_vote(facts):
    """Compare the most recent completed earlier turn to the activity through cutoff.

    A turn confirmed across the tested division is later evidence even when its
    extreme predates the division. Older early turns are kept in the receipt.
    """
    turns = facts['turns']
    return vote_from_turns(facts, turns['prior'][-2:], [*turns['bridging'], *turns['later']])


def separation_priority(raw, *, separated_by, limit=4):
    selected = []
    for rank, pivot, evidence in sorted(raw, key=lambda item: (-item[0], item[1])):
        if rank > 0 and all(abs(pivot - old[0]) > separated_by for old in selected):
            selected.append((pivot, {**evidence, 'geometry_priority': round(rank, 6)}))
        if len(selected) == limit:
            break
    return {f'M{pivot}': evidence for pivot, evidence in sorted(selected)}


def peaked_turns(bars, direction, *, terminal):
    end = len(bars) - 1
    sign, edge = (1, 'High') if direction == 'long' else (-1, 'Low')
    first = max(8, end - 35) if terminal else 8
    last = end if terminal else end - 1
    raw = []
    for i in range(first, last - 2):
        if not sign * bars[i-1][edge] <= sign * bars[i][edge] > sign * bars[i+1][edge]:
            continue
        prior = bars[i-8:i]
        scale = median(row['High'] - row['Low'] for row in prior)
        if scale <= 0:
            continue
        after_end = last - 1 if terminal else min(i+8, last)
        trough = min(range(i+1, after_end+1), key=lambda k: sign * bars[k]['Close'])
        peak = sign * bars[i][edge]
        jump = peak - sign * bars[i-1]['Close']
        retrace = peak - sign * bars[trough]['Close']
        renewed_close = sign * (bars[last]['Close'] - bars[trough]['Close']) if terminal else None
        if terminal and (renewed_close <= 0 or sign * (bars[last]['Close'] - bars[last]['Open']) <= 0):
            continue
        score = min(jump, retrace) / scale
        raw.append((score, i, {
            'window': [i, last if terminal else trough], 'impulse': [i, i],
            'pullback': [i+1, trough], 'renewed_push': [last, last] if terminal else None,
            'peak_price': bars[i][edge], 'previous_close': bars[i-1]['Close'],
            'trough_close': bars[trough]['Close'], 'previous_median_range': scale,
            'peak_extension_in_prior_ranges': round(jump / scale, 6),
            'pullback_in_prior_ranges': round(retrace / scale, 6),
        }))
    return separation_priority(raw, separated_by=4 if terminal else 14)


def shifted_middle(bars, direction):
    end = len(bars)-2
    sign = 1 if direction == 'long' else -1
    candidates = []
    for i in range(32, end-17):
        before = bars[i-8:i]
        scale = median(bar['High'] - bar['Low'] for bar in before)
        if scale <= 0:
            continue
        for width in (1, 2, 3):
            finish = i + width - 1
            after = bars[finish+1:finish+9]
            move = sign * (bars[finish]['Close'] - bars[i-1]['Close'])
            step = sign * (median(bar['Close'] for bar in after) - median(bar['Close'] for bar in before))
            score = min(move, step) / (scale * width**0.5)
            candidates.append((score, i, {
                'window': [i-32, finish+16], 'left_context': [i-32, i-1],
                'transition': [i, finish], 'right_context': [finish+1, finish+16],
                'left_typical_close': median(bar['Close'] for bar in before),
                'right_typical_close': median(bar['Close'] for bar in after),
                'prior_typical_range': scale, 'price_move': round(move, 8), 'median_shift': round(step, 8),
            }))
    return separation_priority(candidates, separated_by=18)


def dl_differences(bars, direction):
    proposal = dl_interval_candidates(bars, direction)
    observed = len(bars) - 1
    sign = 1 if direction == 'long' else -1
    field = 'High' if sign == 1 else 'Low'
    level = max(sign * row[field] for row in bars[observed - 12:observed])
    opened_beyond = sign * bars[observed]['Open'] > level
    closed_beyond = sign * bars[observed]['Close'] > level
    end = observed - int(opened_beyond and closed_beyond)
    # Take the same ranked prices before restoring the chart's price direction.
    # Floor indexes on raw prices select different bars after a long/short reflection.
    closes = sorted(sign * row['Close'] for row in bars[end - 40:end])
    last = len(closes) - 1
    band = sorted((sign * closes[last // 4], sign * closes[3 * last // 4]))
    options = {}
    for name, transition in proposal['transitions'].items():
        group = proposal['candidates'].get(f'{name}:{end}')
        if group is None:
            continue
        lo, hi = group['start_range']
        start = transition['center']
        runs = closing_range_runs(bars, lo, end - 1, band)
        _, visits = observed_band_visits(runs)
        returns = [visit for visit in visits if hi < visit['return_at']]
        if returns:
            options[name] = {'bounds': [lo, hi], 'default_start': start,
                             'first_return': returns[0]['return_at'],
                             'contrast': sum(v['contrast'] for v in transition['evidence'])}
    quick_return = sorted(options, key=lambda name: options[name]['first_return'] - options[name]['default_start'])
    strongest_transition = max(options, key=lambda name: options[name]['contrast'], default=None)
    shortlist = sorted(set(quick_return[:3]) | ({strongest_transition} if strongest_transition else set()),
                       key=lambda name: options[name]['default_start'])
    return proposal, {'end': end, 'band': band, 'options': options, 'shortlist': shortlist,
                      'code_option': quick_return[0] if quick_return else None}


def sweep(bars, starts, end):
    """Classify each cut twice, allowing the terminal candle to be an event or part of the range."""
    if not starts or not 1 <= min(starts) <= max(starts) < end - 1 or end >= len(bars):
        raise ValueError('cut comparison requires visible history on both sides')
    trials = {start: [] for start in sorted(starts)}
    for observed_end in (end - 1, end):
        prefix = bars[:observed_end + 1]
        frame = DataFrame(prefix)
        for scale in SCALES:
            raw, atr = confirmed_swings(frame, scale)
            turns = [{'bar': bar, 'side': side, 'confirmed_at': confirmation,
                      'close': prefix[bar]['Close']} for bar, side, confirmation in raw]
            for start, receipts in trials.items():
                before = [point for point in turns if point['confirmed_at'] < start][-2:]
                after = [point for point in turns if point['confirmed_at'] >= start]
                extrema = {'low': min(prefix[start:], key=lambda bar: bar['Low']),
                           'high': max(prefix[start:], key=lambda bar: bar['High'])}
                facts = {'atr_at_split': float(atr[start - 1]),
                         'later_extrema': {key: {'bar': bar['id'], 'price': bar[key.title()]}
                                           for key, bar in extrema.items()}}
                receipts.append({'last_visible': observed_end, 'scale': scale, 'before': before,
                                 'first_later': after[0] if after else None, 'later_turn_count': len(after),
                                 **facts, 'vote': vote_from_turns(facts, before, after)})
    result = {}
    for start, receipts in trials.items():
        votes = {receipt['vote'] for receipt in receipts}
        status = next(iter(votes)) if len(votes) == 1 else UNKNOWN
        result[start] = {'status': status, 'evidence': receipts}
    return result


def body_bar(bar, band):
    """Return the set of price regions occupied by a candle body."""
    first, last = sorted((bar['Open'], bar['Close']))
    low, high = band
    regions = []
    if first < low:
        regions.append('below')
    if first <= high and last >= low:
        regions.append('inside')
    if last > high:
        regions.append('above')
    return tuple(regions)


def entry_at(bars, cut, end, band):
    if not 3 <= cut or cut + CONFIRMATION_BARS > end or end >= len(bars) or band[0] > band[1]:
        return None
    earlier = bars[cut - 3:cut]
    prior_regions = [body_bar(bar, band) for bar in earlier]
    earlier_side = prior_regions[0]
    if earlier_side not in (('below',), ('above',)) or prior_regions[1] != earlier_side:
        return None
    bar, previous = bars[cut], earlier[-1]
    low, high = band
    if not low <= bar['Close'] <= high:
        return None
    level = low if earlier_side == ('below',) else high
    direction = 1 if earlier_side == ('below',) else -1
    old_open = direction * (previous['Open'] - level) < 0
    old_close = direction * (previous['Close'] - level) < 0
    opens_outside = direction * (bar['Open'] - level) < 0
    if prior_regions[-1] == earlier_side and opens_outside:
        event = 'body_enters_band'
    elif body_bar(bar, band) == ('inside',) and old_open and old_close:
        event = 'gap_into_band'
    elif body_bar(bar, band) == ('inside',) and old_open and low <= previous['Close'] <= high:
        event = 'first_body_inside_after_entry'
    else:
        return None
    next_bars = bars[cut:cut + CONFIRMATION_BARS]
    closed_inside = [row['id'] for row in next_bars if low <= row['Close'] <= high]
    if len(closed_inside) < CONFIRMATION_BARS // 2:
        return None
    return {'event': event, 'old_side': earlier_side[0], 'band': band,
            'event_bar': cut, 'earlier_body_bars': [row['id'] for row in earlier],
            'confirmed_at': next_bars[-1]['id'], 'closes_inside': closed_inside,
            'entry_ohlc': [bar[k] for k in ('Open', 'High', 'Low', 'Close')]}


def observations(bars, cut, end, terminal_band):
    facts = {'terminal': entry_at(bars, cut, end, terminal_band)}
    for width in HORIZONS:
        # This band is a comparison of the following historical closes. The entry bar
        # and the possible terminal departure do not create their own reference band.
        if cut + width >= end:
            continue
        low, _, high = quantiles([bar['Close'] for bar in bars[cut + 1:cut + 1 + width]],
                                 n=4, method='inclusive')
        facts[str(width)] = entry_at(bars, cut, end, [low, high])
    return {key: fact for key, fact in facts.items() if fact is not None}


def choose(measured, points):
    ordered = sorted(measured['shortlist'], key=lambda i: (
        measured['options'][i]['first_return'] - measured['options'][i]['default_start']))
    alternatives = []
    for order, name in enumerate(ordered):
        option = measured['options'][name]
        for start in range(option['bounds'][0], option['bounds'][1] + 1):
            events = points.get(start, {})
            if events:
                alternatives.append((-len(events), order, abs(start - option['default_start']), start))
    return min(alternatives)[-1] if alternatives else None


def propose_body_entry(bars, direction):
    _, measured = dl_differences(bars, direction)
    end = measured['end']
    options = measured['options']
    starts = {start for name in measured['shortlist']
              for start in range(options[name]['bounds'][0], options[name]['bounds'][1] + 1)}
    cuts = sweep(bars, starts, end) if starts else {}
    survivors = [cut for cut, facts in cuts.items() if facts['status'] != 'one_accumulation']
    observed = {cut: observations(bars, cut, end, measured['band']) for cut in survivors}
    events = {cut: facts for cut, facts in observed.items() if facts}
    selected = choose(measured, events)
    sensitivity = {scope: choose(measured, {cut: {key: fact for key, fact in facts.items() if key != scope}
                                            for cut, facts in events.items()})
                   for scope in ('terminal', *(str(width) for width in HORIZONS))}
    return {'window': [selected, end] if selected is not None else None,
            'right_endpoint': end, 'survivors': survivors, 'events': events,
            'selected_start_without_view': sensitivity}


def first_reactions(bars, direction, band, end):
    """Retain the first directional response after prices have entered the area."""
    sign, edge = (1, 'High') if direction == 'long' else (-1, 'Low')
    runs = closing_range_runs(bars, 0, end - 1, band)
    facts = {}
    for outside, inside in zip(runs, runs[1:]):
        if outside['state'] == 'inside' or outside['length'] < 2 or inside['state'] != 'inside':
            continue
        left, right = inside['span']
        for cut in range(left + 1, min(right + 1, end - CONFIRMATION_BARS + 1)):
            bar, prior = bars[cut], bars[cut - 1]
            if sign * bar['Close'] <= sign * prior[edge]:
                continue
            # A response earlier in the same visit already establishes its time.
            if sign * (prior['Close'] - prior['Open']) < 0:
                confirmation = bars[cut: cut + CONFIRMATION_BARS]
                in_band = [b['id'] for b in confirmation if band[0] <= b['Close'] <= band[1]]
                if len(in_band) >= CONFIRMATION_BARS // 2:
                    facts[cut] = {'outside': outside['span'], 'first_entry': left,
                                  'opposing_bar': prior['id'], 'reaction_bar': cut,
                                  'closes_in_band': in_band, 'confirmed_at': confirmation[-1]['id']}
            break
    return facts


def rear_windows(bars, direction, end, band, candidates):
    """Find a distinct rear area after a displacement, retreat and renewed visits."""
    sign = 1 if direction == 'long' else -1
    upper, lower = ('High', 'Low') if sign == 1 else ('Low', 'High')
    result = {}
    for shift in shifted_middle(bars, direction).values():
        first, finish = shift['transition']
        if min(shift['price_move'], shift['median_shift']) <= shift['prior_typical_range']:
            continue
        edge = max(bars[first-8:first], key=lambda bar: sign * bar[upper])
        limit = min(shift['right_context'][1], end - CONFIRMATION_BARS)
        first_retreat = None
        for cut in range(finish + 1 + CONFIRMATION_BARS, limit + 1):
            bar = bars[cut]
            prior_range = min(bars[cut-CONFIRMATION_BARS:cut], key=lambda b: sign * b['Close'])
            if sign * bar['Close'] < min(sign * prior_range['Close'], sign * bar['Open']):
                first_retreat = (cut, prior_range)
                break
        if first_retreat is None:
            continue
        cut, prior_range = first_retreat
        if cut not in candidates:
            continue
        extreme = min(bars[finish+1:end+1], key=lambda b: sign * b[lower])
        if sign * extreme[lower] <= sign * edge[upper]:
            continue
        runs = closing_range_runs(bars, cut, end - 1, band)
        entry, visits = observed_band_visits(runs)
        if visits:
            result[cut] = {'span': [cut, end], 'displacement': [first, finish],
                           'previous_extreme': [edge['id'], edge[upper]],
                           'post_shift_extreme': [extreme['id'], extreme[lower]],
                           'retreat_reference_close': [prior_range['id'], prior_range['Close']],
                           'retreat_close': bars[cut]['Close'],
                           'new_area_entry': entry, 'new_area_first_return': visits[0]}
    return result


def predict(packet):
    bars, direction = packet['bars'], packet['direction']
    if not bars or bars[-1]['time'] != packet['cutoff'] or direction not in ('long', 'short'):
        raise ValueError('invalid frozen cutoff or direction')
    baseline = propose_body_entry(bars, direction)
    _, measured = dl_differences(bars, direction)
    end, band = measured['end'], measured['band']
    candidates = set(baseline['survivors'])
    reaction = {cut: item for cut, item in first_reactions(bars, direction, band, end).items()
                if cut in candidates}
    events = {cut: dict(items) for cut, items in baseline['events'].items()}
    for cut, fact in reaction.items():
        events.setdefault(cut, {})['first_reaction'] = fact
    selected = choose(measured, events)
    rear = rear_windows(bars, direction, end, band, candidates)
    return {'baseline_main': baseline['window'],
            'ranked_main': [selected, end] if selected is not None else None,
            'rear': next(iter(rear.values()))['span'] if len(rear) == 1 else None,
            'rear_candidates': rear, 'first_reactions': reaction,
            'ranked_starts': sorted(events), 'previous_ranked_starts': sorted(baseline['events'])}


def anchors(prediction):
    baseline = prediction['baseline_main']
    if prediction['rear']:
        cut, end = prediction['rear']
        displacement = prediction['rear_candidates'][str(cut)]['displacement']
        return displacement[0] - 32, cut, end, 'rear_control'
    if baseline:
        cut, end = baseline
        early = [int(start) for start in prediction['first_reactions']
                 if int(start) < cut and int(start) not in prediction['previous_ranked_starts']]
        if len(early) == 1:
            return early[0], cut, end, 'competing_main'
    return None


def compare_packet(bars, start, cut, end, band, direction):
    relationships = {}
    facts_by_scale = {}
    for scale in SCALES:
        facts = measure(bars, start, cut, end, band, scale=scale)
        turns = facts['turns']
        key = f'S{scale:g}'
        facts_by_scale[key] = {
            'scale': scale,
            'earlier_confirmed': turns['prior'][-2:],
            'confirmed_after_division': [*turns['bridging'], *turns['later']],
            'later_extrema': facts['later_extrema'],
            'typical_range_at_division': facts['atr_at_split'],
        }
        relationships[key] = boundary_turn_vote(facts)
    context = measure(bars, start, cut, end, band)
    returns = context['completed_prior_returns']
    packet = {'left': {'ids': [start, cut - 1]}, 'right': {'ids': [cut, end]},
              'market_direction': direction, 'cutoff': bars[-1]['time'],
              'shared_price_reference': band, 'prior_complete_returns': returns,
              'boundary_ohlc': [{k: bar[k] for k in ('id', 'Open', 'High', 'Low', 'Close')}
                                for bar in bars[cut - 2:cut + 2]],
              'scale_evidence': facts_by_scale}
    return packet, context, relationships


def earlier_window_review(bars, start, cut, end, band, direction):
    """Require established two-sided movement and a later return to the same region."""
    packet, _, relationships = compare_packet(bars[:end + 1], start, cut, end, band, direction)
    before = packet['prior_complete_returns']
    after = [event for event in completed_returns(bars, end, band)
             if event['initial_close'] >= cut]
    prior_sides = {event['side'] for event in before}
    repeated_sides = prior_sides & {event['side'] for event in after}
    agrees = (SAME in relationships.values() and SEPARATE not in relationships.values()
              and prior_sides == {'above', 'below'} and bool(repeated_sides))
    return {'earlier_window': [start, end] if agrees else None, 'division': cut,
            'price_band': band, 'scale_votes': relationships,
            'before_returns': before, 'after_returns': after,
            'repeated_sides': sorted(repeated_sides)}


def review_main_candidate(bars, direction, prediction):
    if prediction['rear']:
        return None
    pick = anchors(prediction)
    if pick is None:
        return None
    start, cut, end, _ = pick
    _, measured = dl_differences(bars, direction)
    if end != measured['end']:
        raise ValueError('selection does not bind to the frozen right endpoint')
    return earlier_window_review(bars, start, cut, end, measured['band'], direction)


def review_earlier_entries(bars, direction, main, measured, entries):
    start, end = main
    comparisons = {}
    for cut in entries:
        if cut < start:
            proof = earlier_window_review(bars, cut, start, end, measured['band'], direction)
            if proof['earlier_window']:
                comparisons[cut] = proof
    chosen = choose(measured, {cut: entries[cut] for cut in comparisons})
    return {'chosen_start': chosen, 'comparisons': comparisons}


def review_local_handoff(bars, direction, main, measured, surviving):
    """Keep a short handoff if the selected family's band was already reached."""
    start, end = main
    band = measured['band']
    neighbors = {
        cut
        for name in measured['shortlist']
        for lo, hi in [measured['options'][name]['bounds']]
        if lo <= start <= hi
        for cut in range(lo, start)
        if cut in surviving
    }
    visits = [event for event in completed_returns(bars, end, band) if event['initial_close'] >= start]
    sign, edge = (1, 'Low') if direction == 'long' else (-1, 'High')
    candidates = {}
    for shift in shifted_middle(bars, direction).values():
        first, last = shift['transition']
        cut = last + 1
        if cut not in neighbors or not visits:
            continue
        if min(shift['price_move'], shift['median_shift']) <= shift['prior_typical_range']:
            continue
        prior = bars[first-8:first]
        reference = median(sign * bar['Close'] for bar in prior)
        entered = next((bar['id'] for bar in bars[cut:start]
                        if band[0] <= bar['Close'] <= band[1]), None)
        returned_to_prior = any(sign * bar[edge] <= reference for bar in bars[cut:end])
        if entered is not None and not returned_to_prior:
            candidates[cut] = {'displacement': [first, last],
                               'prior_close_reference': sign * reference,
                               'first_band_close_before_selected': entered,
                               'confirmed_later_return': visits[0]}
    return {'chosen_start': next(iter(candidates), None) if len(candidates) == 1 else None,
            'comparisons': candidates}


def refine_main(bars, direction, main):
    _, measured = dl_differences(bars, direction)
    if main[1] != measured['end']:
        raise ValueError('onset review must retain the frozen right endpoint')
    evidence = propose_body_entry(bars, direction)
    earlier = review_earlier_entries(bars, direction, main, measured, evidence['events'])
    if earlier['chosen_start'] is not None:
        main = [earlier['chosen_start'], main[1]]
    handoff = review_local_handoff(bars, direction, main, measured, set(evidence['survivors']))
    if handoff['chosen_start'] is not None:
        main = [handoff['chosen_start'], main[1]]
    gap = review_gap_approach(bars, main[0], measured, evidence['events'])
    if gap['chosen_start'] is not None:
        main = [gap['chosen_start'], main[1]]
    band_step = review_separate_entry_band(bars, main[0], evidence['events'])
    if band_step['chosen_start'] is not None:
        main = [band_step['chosen_start'], main[1]]
    return main, {'earlier_entries': earlier, 'local_handoff': handoff,
                  'gap_approach': gap, 'separate_entry_band': band_step}


def review_gap_approach(bars, start, measured, events):
    """A gap into the terminal band can precede entry into the local balance."""
    initial = events.get(start, {}).get('terminal')
    if not initial or initial['event'] != 'gap_into_band':
        return {'chosen_start': None, 'comparisons': {}}
    side = initial['old_side']
    sign = 1 if side == 'below' else -1
    scopes = [measured['options'][name]['bounds'] for name in measured['shortlist']]
    comparisons = {}
    for cut, items in events.items():
        if not any(first <= start < cut <= last for first, last in scopes):
            continue
        closes = [sign * bar['Close'] for bar in bars[start:cut+1]]
        if any(a >= b for a, b in pairwise(closes)):
            continue
        entries = {name: item for name, item in items.items()
                   if item['event'] == 'first_body_inside_after_entry' and item['old_side'] == side
                   and body_bar(bars[start], item['band']) == (side,)}
        if entries:
            comparisons[cut] = entries
    return {'chosen_start': next(iter(comparisons)) if len(comparisons) == 1 else None,
            'initial_gap': initial, 'comparisons': comparisons}


def review_separate_entry_band(bars, start, events):
    """Distinguish an older price shelf from the first full body in a separate band."""
    alternatives = {}
    for horizon in map(str, HORIZONS):
        old_entry = events.get(start, {}).get(horizon)
        if not old_entry or old_entry['event'] != 'body_enters_band':
            continue
        side = old_entry['old_side']
        sign = 1 if side == 'below' else -1
        old_edge = max(sign * price for price in old_entry['band'])
        for cut, views in events.items():
            entry = views.get(horizon)
            if (cut <= start + 1 or not entry or entry['old_side'] != side
                    or entry['event'] != 'first_body_inside_after_entry'):
                continue
            near = min(sign * price for price in entry['band'])
            if (old_edge < near and sign * bars[cut-1]['Close'] >= near
                    and all(sign * row['Close'] < near for row in bars[start:cut-1])):
                alternatives.setdefault(cut, {})[horizon] = {
                    'earlier_band': old_entry['band'], 'entry_band': entry['band'],
                    'first_entry_close': cut - 1,
                }
    return {'chosen_start': next(iter(alternatives)) if len(alternatives) == 1 else None,
            'comparisons': alternatives}


def select_structure(frozen, direction):
    """Choose a structure using only the candles visible at the stated cutoff."""
    dataset = frozen['dataset']
    bars = dataset['bars']
    if direction not in ('long', 'short') or len(bars) < 48:
        return {'main': None, 'rear': None, 'reason': 'known_direction_and_history_required'}
    evidence = predict({'bars': bars, 'direction': direction, 'cutoff': dataset['cutoff']})
    main, rear = evidence['baseline_main'], evidence['rear']
    earlier = review_main_candidate(bars, direction, evidence)
    if earlier and earlier['earlier_window']:
        main = earlier['earlier_window']
    if main and not rear:
        main, onset = refine_main(bars, direction, main)
        evidence['main_onset_review'] = onset
    if main and rear and not main[0] < rear[0] <= rear[1] <= main[1]:
        main = None
    return {'main': main, 'rear': rear, 'evidence': evidence}


def measured_patterns(bars, direction):
    if not bars or direction not in ('long', 'short'):
        raise ValueError('contour measurement requires a frozen series and direction')
    sign = 1 if direction == 'long' else -1
    observed = bars[-1]
    patterns = {feature: {} for feature in ('early_steep', 'split_contour', 'tail_direct_up')}
    for name, trace in peaked_turns(bars, direction, terminal=False).items():
        if min(trace['peak_extension_in_prior_ranges'], trace['pullback_in_prior_ranges']) > 1:
            patterns['early_steep'][name] = trace
    for name, trace in shifted_middle(bars, direction).items():
        if min(trace['price_move'], trace['median_shift']) > trace['prior_typical_range']:
            patterns['split_contour'][name] = trace
    for name, trace in peaked_turns(bars, direction, terminal=True).items():
        trough = trace['pullback'][1]
        after_pullback = observed['id'] - trough - 1
        takes_prior_peak = sign * (observed['Close'] - trace['peak_price']) > 0
        body = sign * (observed['Close'] - observed['Open'])
        if takes_prior_peak and 0 <= after_pullback < 4 and body > trace['previous_median_range']:
            patterns['tail_direct_up'][name] = {**trace, 'closed_after_prior_peak': True,
                                                'closed_candles_after_pullback_before_push': after_pullback}
    return patterns


def preceding_rejection(bars, direction, main, candidates):
    """Find an earlier spike that subsided into the measured balance."""
    start, end = main
    if end - start < 2:
        return None
    sign, far = (1, 'High') if direction == 'long' else (-1, 'Low')
    band = bars[start:end]
    middle = median(sign * bar['Close'] for bar in band)
    far_edge = max(sign * bar[far] for bar in band)
    found = []
    for trace in candidates.values():
        impulse, pullback_end = trace['window']
        if pullback_end >= start or sign * bars[impulse]['Close'] <= far_edge:
            continue
        peak = sign * trace['peak_price']
        if any(sign * row[far] >= peak for row in bars[pullback_end + 1:end + 1]):
            continue
        first = next((row for row in bars[pullback_end + 1:start]
                      if sign * row['Close'] <= middle), None)
        if first is not None:
            found.append({**trace, 'balance': main, 'balance_median': sign * middle,
                          'return_to_balance_reference': first['id'],
                          'former_extreme_not_revisited_through': end})
    return found[0] if len(found) == 1 else None
