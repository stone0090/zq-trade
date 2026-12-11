"""Resolve candidate release episodes from the visible K-line prefix."""

from collections import defaultdict
from math import isfinite
from statistics import median


def closed_reaction(bars, band, span, side):
    lo,hi=band
    first,last=span
    if not 0 < lo <= hi or not all(isfinite(p) for p in band):
        raise ValueError('invalid band')
    if side not in ('long','short') or not 0 < first <= last < len(bars):
        raise ValueError('invalid observation')
    sign, edge, inner, extreme = (1,hi,lo,'Low') if side=='long' else (-1,lo,hi,'High')
    before = bars[first-1]
    facts=[]
    for index in range(first,last+1):
        row=bars[index]
        o,h,l,c=[row[k] for k in ('Open','High','Low','Close')]
        if not all(isfinite(p) for p in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('invalid observed OHLC')
        hit = l<=hi and h>=lo
        beyond = sign*(c-edge)>0
        facts.append({'id':index,'time':row['time'],'ohlc':[o,h,l,c],
                      'range_contact':hit, 'open_above_reference_in_direction':sign*(o-edge)>0,
                      'near_extreme_distance':round(sign*(row[extreme]-edge),8),
                      'close_beyond':beyond,
                      'same_bar_contact_and_close_beyond':hit and beyond,
                      'body_through_outer_edge':sign*(o-edge)<=0<sign*(c-edge),
                      'body_through_entire_band':sign*(o-inner)<0<sign*(c-edge),
                      'body_move_in_direction':round(sign*(c-o),8)})
    return {'window':[first,last],'prior_close':before['Close'],'band':list(band),
            'bars':facts,'any_current_contact':any(b['range_contact'] for b in facts),
            'same_bar_recovery':any(b['same_bar_contact_and_close_beyond'] for b in facts),
            'terminal_close_beyond':facts[-1]['close_beyond']}


def confirmation_clock(bars, band, span, direction):
    """Measure closed bars at a named candidate band without assigning a DN grade."""
    measured = closed_reaction(bars, band, span, direction)
    low, high = measured['band']
    sign, edge = (1, high) if direction == 'long' else (-1, low)
    prior_close = measured['prior_close']
    departure = None
    for observation in measured['bars']:
        opened, _, _, closed = observation['ohlc']
        was_beyond = sign * (prior_close - edge) > 0
        beyond = observation['close_beyond']
        gap_past_edge = not was_beyond and sign * (opened - edge) > 0
        if beyond and not was_beyond:
            departure = observation['id']
            phase = 'first_outside_close'
        elif beyond:
            phase = 'outside_continuation'
        elif was_beyond:
            departure = None
            phase = 'return_inside'
        else:
            phase = 'inside'
        observation.update(
            phase=phase,
            known_departure_bar=departure,
            prior_close=prior_close,
            opening_gap_from_previous_close=round(opened - prior_close, 8),
            open_gap_past_edge=gap_past_edge,
        )
        prior_close = closed
    return measured


def historical_levels(bars, watch_start, direction, *, history_length=128):
    """Propose reachable prior levels without allowing the observed move to choose them."""
    if direction not in ('long', 'short') or not 5 <= watch_start < len(bars):
        raise ValueError('need prior history and an explicit direction')
    sign, field = (1, 'High') if direction == 'long' else (-1, 'Low')
    start = max(0, watch_start-history_length)
    indices = range(max(1, start+1), watch_start-1)
    pivots = [i for i in indices
              if sign*bars[i][field] >= sign*bars[i-1][field]
              and sign*bars[i][field] > sign*bars[i+1][field]]
    width = median(bar['High']-bar['Low'] for bar in bars[start:watch_start])
    if not pivots or width <= 0:
        return {}
    reference = bars[watch_start-1]['Close']
    ordered = sorted((i for i in pivots if sign*(bars[i][field]-reference) >= -0.5*width),
                     key=lambda i: (sign*bars[i][field], i))
    clusters = []
    for index in ordered:
        if not clusters or abs(bars[index][field]-bars[clusters[-1][0]][field]) > 0.5*width:
            clusters.append([index])
        else:
            clusters[-1].append(index)
    repeated = [group for group in clusters if max(group)-min(group) > 2]
    options = {}
    for group in repeated:
        prices = [bars[i][field] for i in group]
        band = [min(prices), max(prices)]
        options[f'P{len(options)+1}'] = {'band': band, 'witnesses': sorted(group)}
    outer = max(pivots, key=lambda i: sign*bars[i][field])
    extreme = bars[outer][field]
    if all(not x['band'][0] <= extreme <= x['band'][1] for x in options.values()):
        options['outer'] = {'band': [extreme, extreme], 'witnesses': [outer]}
    return options


def fixed_confirmation_packet(bars, span, direction):
    start, stop = span
    if stop != len(bars)-1 or not 0 < start <= stop:
        raise ValueError('confirmation must stop on the last frozen bar')
    levels = historical_levels(bars, start, direction)
    sign = 1 if direction == 'long' else -1
    items = list(levels)
    kept = set(items)
    if len(items) > 7:
        # The current close only selects among prices already found in prior
        # history. Keep the closest reference on each side as well as breadth.
        kept = {items[(len(items)-1)*i//4] for i in range(5)}
        close = sign * bars[stop]['Close']
        relative = {key: sign*levels[key]['band'][1 if sign == 1 else 0] - close for key in items}
        for found in ([key for key in items if relative[key] <= 0],
                      [key for key in items if relative[key] > 0]):
            if found:
                kept.add(min(found, key=lambda key: abs(relative[key])))
    candidates = {}
    for name, candidate in levels.items():
        if name not in kept:
            continue
        clock = confirmation_clock(bars, candidate['band'], span, direction)
        observation = clock['bars'][-1]
        candidates[name] = {**candidate, 'first_outside_close': observation['known_departure_bar'],
                            'observation': observation}
    return {'observation_bar': stop, 'direction': direction, 'candidates': candidates}


def pre_observation_paths(bars, direction):
    observed = len(bars) - 1
    sign = 1 if direction == 'long' else -1
    price_nearest = min if direction == 'long' else max
    near_idx = 2 if direction == 'long' else 1
    prospects = {}
    for prior in (5, 10, 16, 24):
        first = observed - prior
        bands = fixed_confirmation_packet(bars, (first, observed), direction)['candidates']
        for level in bands.values():
            band = level['band']
            timed = confirmation_clock(bars, band, (first, observed), direction)['bars']
            for bar in timed[:-1]:
                index = bar['id']
                if (bar['phase'] != 'first_outside_close'
                        or not (bar['body_through_outer_edge'] or bar['open_gap_past_edge'])):
                    continue
                key = tuple(band), index
                if key in prospects:
                    continue
                stop = index
                while stop + 1 < observed and sign * (bars[stop + 1]['Close'] - bars[stop]['Close']) > 0:
                    stop += 1
                trailing = [r for r in timed if index < r['id'] < observed]
                prospects[key] = {
                    'band': band,
                    'old_band_witnesses': level['witnesses'],
                    'departure': {'bar': index, 'ohlc': bar['ohlc'],
                                  'body_cross': bar['body_through_outer_edge'],
                                  'open_gap': bar['open_gap_past_edge']},
                    'initial_directional_run': [index, stop],
                    'later_span': [stop + 1, observed - 1] if stop + 1 < observed else None,
                    'post_departure_contacts_before_observation': [
                        r['id'] for r in trailing if r['range_contact']],
                    'contact_ids_after_initial_run': [
                        r['id'] for r in trailing if r['id'] > stop and r['range_contact']],
                    'observation_contacts_band': timed[-1]['range_contact'],
                    'closest_post_departure_extreme': price_nearest(
                        (r['ohlc'][near_idx] for r in timed if r['id'] > index), default=None),
                }
    ordered = sorted(prospects.values(), key=lambda p: (p['departure']['bar'], sign * p['band'][0]))
    return {f'P{i}': path for i, path in enumerate(ordered, 1)}


def episode_candidates(bars, direction, paths):
    groups = defaultdict(dict)
    observed = len(bars) - 1
    sign = 1 if direction == 'long' else -1
    for name, path in paths.items():
        if len(path['old_band_witnesses']) >= 2:
            groups[path['departure']['bar']][name] = path
    ranked = []
    for index, bands in groups.items():
        body = sign * (bars[index]['Close'] - bars[index]['Open'])
        ratios = []
        for width in (8, 16, 24):
            height = median(bar['High'] - bar['Low'] for bar in bars[max(0, index - width):index])
            ratios.append(body / height if height > 0 else 0.)
        if body > 0:
            ranked.append((median(ratios), index, bands))
    strongest = sorted(ranked, key=lambda row: (-row[0], row[1]))[:2]
    result = {}
    for magnitude, index, bands in sorted(strongest, key=lambda row: row[1]):
        result[f'E{index}'] = {'bar': index, 'body_in_prior_median_ranges': round(magnitude, 5),
                                'departure_time': bars[index]['time'], 'paths': bands}
    if len(result) == 2:
        early, later = result.values()
        intervening = bars[early['bar'] + 1:later['bar']]
        # The structural task must be decidable at the later departure itself.
        earlier_traded_again = {name: [bar['id'] for bar in intervening
                                       if bar['Low'] <= path['band'][1] and bar['High'] >= path['band'][0]]
                                for name, path in early['paths'].items()}
    else:
        earlier_traded_again = {}
    return {'observed': observed, 'episodes': result,
            'earlier_band_contacts_before_later_event': earlier_traded_again}


def retest_after_episode(episode):
    # Count a physical touch, not whether a touching bar became a proper retest.
    # A missing touch can rule out the specific retest-plus-adjustment condition.
    contacts = {key: bool(item['post_departure_contacts_before_observation']
                          or item['observation_contacts_band'])
                for key, item in episode['paths'].items()}
    return {'retest_and_adjustment_present': False if contacts and not any(contacts.values()) else None,
            'path_touch_seen': contacts, 'sf_grade': None}


def assess_release_role(packet, response):
    if set(response) != {'binding', 'episode', 'later_role'} or response['binding'] != packet['binding']:
        raise ValueError('answer has a different episode binding')
    earlier, later = sorted(packet['episodes'], key=lambda name: packet['episodes'][name]['bar'])
    choices = {None: 'unclear', earlier: 'continuation', later: 'new_release'}
    selected = response['episode']
    if selected not in choices or response['later_role'] != choices[selected]:
        raise ValueError('later role contradicts the identified parent episode')
    return {'episode': selected, 'later_role': response['later_role']}


def closed_retest_sequence(bars, band, departure, cutoff, side):
    """Measure returns to an earlier price band within one closed-candle prefix."""
    if type(departure) is not int or type(cutoff) is not int or not 0 < departure < cutoff < len(bars):
        raise ValueError('departure must precede the frozen observation')
    series = closed_reaction(bars, band, [departure, cutoff], side)
    first, *later = series['bars']
    if first['id'] != departure or not first['close_beyond']:
        raise ValueError('departure did not close beyond the earlier price band')
    # Use the quoted excursion directly. A rounded display distance may turn
    # a valid near-tick separation into an apparent touch.
    is_away = (lambda row: row['ohlc'][2] > band[1]) if side == 'long' else (
        lambda row: row['ohlc'][1] < band[0])
    away = departure if is_away(first) else None
    episodes = []
    adjacent_contacts = []
    skipped_band = []
    for row in later:
        i = row['id']
        if row['range_contact']:
            if away is None:
                adjacent_contacts.append(i)
            elif episodes and episodes[-1]['touch_span'][1] == i - 1:
                episodes[-1]['touch_span'][1] = i
            else:
                episodes.append({'touch_span': [i, i], 'established_away_at': away, 'first_recovery': None})
        elif is_away(row):
            away = i
        else:
            # A gap back to the old side never traded the reference band.
            skipped_band.append(i)
            away = None
        if (episodes and episodes[-1]['first_recovery'] is None and row['close_beyond']
                and (row['range_contact'] or episodes[-1]['touch_span'][1] < i)):
            episodes[-1]['first_recovery'] = i
    observed = later[-1]
    reaction_on_cutoff = (observed['same_bar_contact_and_close_beyond'] and bool(episodes)
                          and episodes[-1]['touch_span'][1] == cutoff)
    return {'band': list(band), 'departure': departure, 'observation': observed,
            'contacts_before_full_separation': adjacent_contacts, 'gaps_back_without_touch': skipped_band,
            'retest_episodes': episodes, 'terminal_contact_after_separation_and_recovery': reaction_on_cutoff,
            'any_touch_after_departure': any(row['range_contact'] for row in later),
            'adjustment_sufficient': None}

